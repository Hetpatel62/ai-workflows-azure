"""Offline tests: the model and search are faked, so these check code paths, not answer quality."""
import hashlib, hmac, json, os, tempfile
os.chdir(tempfile.mkdtemp())
os.environ.update(DATABASE_URL="sqlite:///t.db", ERP_API_KEY="k", WEBHOOK_SECRET="s", STAFF_CODE="st", MANAGER_CODE="mg")
import pytest
from fastapi.testclient import TestClient
from app import agent, llm, search
from app.main import app

client = TestClient(app)
agent.erp_client = client

def fake(system, user, schema):
    if schema is agent.Extracted:
        kind = "refund" if "refund" in user else "quote"
        return schema(kind=kind, sku="PX-200", quantity=3, order_id="SO-1042"), 1, 1
    if schema is agent.Draft:
        return schema(reply="Draft"), 1, 1
    return schema(answerable=True, answer="24 months", citations=["made-up" if "fake" in user else "a"]), 1, 1

@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(llm, "structured", fake)
    monkeypatch.setattr(search, "retrieve", lambda q, r: [{"id": "a", "source": "manual", "content": "24 months"}])

def ticket(text):
    return client.post("/api/tickets", json={"body": text}).json()

def decide(t, code):
    return client.post(f"/api/tickets/{t['id']}/decision", json={"approved": True}, headers={"x-access-code": code})

def test_answer_and_invalid_citation():
    assert client.post("/api/ask", json={"question": "warranty?"}).json()["declined"] is False
    assert client.post("/api/ask", json={"question": "fake source"}).json()["declined"] is True

def test_approval_flow():
    t = ticket("quote please")
    assert t["status"] == "pending"
    assert decide(t, "").status_code == 403
    assert decide(t, "st").json()["status"] == "approved"
    assert decide(t, "st").status_code == 409

def test_refund_needs_manager():
    t = ticket("refund please")
    assert decide(t, "st").status_code == 403
    assert decide(t, "mg").status_code == 200

def test_erp_outage(monkeypatch):
    monkeypatch.setattr(agent, "erp_get", lambda *a: (_ for _ in ()).throw(ConnectionError("ERP unavailable")))
    assert ticket("quote please")["status"] == "needs_human"

def test_webhook_signature():
    body = json.dumps({"body": "quote please"}).encode()
    assert client.post("/api/webhooks/ticket", content=body, headers={"x-signature": "no"}).status_code == 401
    sig = hmac.new(b"s", body, hashlib.sha256).hexdigest()
    assert client.post("/api/webhooks/ticket", content=body, headers={"x-signature": sig}).json()["status"] == "pending"

def test_daily_limit(monkeypatch):
    monkeypatch.setenv("DAILY_LIMIT", "0")
    assert client.post("/api/ask", json={"question": "warranty?"}).status_code == 429
