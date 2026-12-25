import hashlib, hmac, json, logging, time, uuid
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from langgraph.types import Command
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update
from . import agent, db, rag
from .config import env, role_for

app = FastAPI(title="AI workflows")

def role(x_access_code: str = Header("")):
    return role_for(x_access_code)

def quota():
    if not db.take_quota():
        raise HTTPException(429, "Daily demo limit reached. Try tomorrow.")

class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)

class Ticket(BaseModel):
    body: str = Field(min_length=3, max_length=2000)

class Decision(BaseModel):
    approved: bool
    reply: str = Field("", max_length=4000)

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")

@app.post("/api/ask")
def ask(q: Question, r: str = Depends(role)):
    quota()
    try:
        return rag.ask(q.question, r)
    except Exception:
        logging.exception("ask failed")
        raise HTTPException(502, "The assistant is unavailable. Try again shortly.")

def process(body):
    quota()
    tid = str(uuid.uuid4())
    db.run(insert(db.tickets).values(id=tid, status="processing", body=body, created=time.time()))
    try:
        s = agent.graph().invoke({"ticket_id": tid, "body": body}, {"configurable": {"thread_id": tid}})
        fields = {"status": "needs_human" if s.get("failed") else "pending", "kind": s["info"]["kind"],
                  "draft": s.get("draft", ""), "flag": s.get("flag", ""), "created": time.time()}
    except Exception:
        logging.exception("ticket failed")
        db.log(tid, "Processing failed, needs a person")
        fields = {"status": "needs_human", "draft": "", "flag": "Processing failed"}
    db.run(update(db.tickets).where(db.tickets.c.id == tid).values(**fields))
    return view(tid)

def view(tid):
    rows = db.run(select(db.tickets).where(db.tickets.c.id == tid))
    if not rows:
        raise HTTPException(404, "Ticket not found")
    entries = db.run(select(db.logs.c.at, db.logs.c.message).where(db.logs.c.ticket == tid).order_by(db.logs.c.id))
    return {**rows[0], "log": entries}

@app.post("/api/tickets")
def create_ticket(t: Ticket):
    return process(t.body)

@app.post("/api/webhooks/ticket")
async def inbound(request: Request, x_signature: str = Header("")):
    raw, secret = await request.body(), env("WEBHOOK_SECRET")
    if not secret or not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest().encode(), x_signature.encode()):
        raise HTTPException(401, "Bad signature")
    try:
        ticket = Ticket(**json.loads(raw))
    except Exception:
        raise HTTPException(422, "Invalid ticket")
    from starlette.concurrency import run_in_threadpool
    result = await run_in_threadpool(process, ticket.body)
    return {"ticket_id": result["id"], "status": result["status"]}

@app.post("/api/tickets/{tid}/decision")
def decide(tid: str, d: Decision, r: str = Depends(role)):
    t = view(tid)
    if t["kind"] == "refund" and r != "manager":
        raise HTTPException(403, "Refunds need a manager")
    if r == "public" and env("PUBLIC_APPROVAL", "false") != "true":
        raise HTTPException(403, "Staff access code required")
    claimed = db.run(update(db.tickets).where(db.tickets.c.id == tid, db.tickets.c.status == "pending").values(status="processing"))
    if claimed != 1:
        raise HTTPException(409, "Ticket is not waiting for approval")
    try:
        s = agent.graph().invoke(Command(resume=d.model_dump()), {"configurable": {"thread_id": tid}})
    except Exception:
        logging.exception("decision failed")
        db.run(update(db.tickets).where(db.tickets.c.id == tid).values(status="needs_human"))
        raise HTTPException(502, "Could not complete. Ticket moved to manual handling.")
    db.run(update(db.tickets).where(db.tickets.c.id == tid).values(status=s["outcome"], decided=time.time(), draft=s["final"]))
    return view(tid)

@app.get("/api/metrics")
def metrics(r: str = Depends(role)):
    if r != "manager":
        raise HTTPException(403, "Manager access code required")
    c, t = db.calls.c, db.tickets.c
    m = db.run(select(func.count(c.id).label("questions"), func.avg(c.ms).label("avg_ms"), func.sum(c.declined).label("declined"),
                      func.sum(c.tokens_in).label("tokens_in"), func.sum(c.tokens_out).label("tokens_out")))[0]
    price_in, price_out = float(env("PRICE_IN_PER_M", "0")), float(env("PRICE_OUT_PER_M", "0"))
    m["answer_cost_usd"] = ((m["tokens_in"] or 0) * price_in + (m["tokens_out"] or 0) * price_out) / 1e6 if price_in and price_out else None
    done = db.run(select(t.created, t.decided).where(t.status.in_(["sent", "approved"])))
    manual = float(env("MANUAL_MINUTES", "6"))
    m["approved_tickets"] = len(done)
    m["estimated_minutes_saved"] = round(sum(manual - (x["decided"] - x["created"]) / 60 for x in done), 1)
    return m

def erp_auth(x_api_key: str = Header("")):
    if not env("ERP_API_KEY") or x_api_key != env("ERP_API_KEY"):
        raise HTTPException(401, "Bad API key")

def one(stmt):
    rows = db.run(stmt)
    if not rows:
        raise HTTPException(404, "Not found")
    return rows[0]

@app.get("/api/erp/parts/{sku}", dependencies=[Depends(erp_auth)])
def part(sku: str):
    return one(select(db.parts).where(db.parts.c.sku == sku))

@app.get("/api/erp/orders/{oid}", dependencies=[Depends(erp_auth)])
def order(oid: str):
    return one(select(db.orders).where(db.orders.c.id == oid))
