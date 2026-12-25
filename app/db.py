import datetime as dt
from functools import lru_cache
from sqlalchemy import (Column, Float, Integer, MetaData, String, Table, Text,
                        create_engine, insert, select, update)
from sqlalchemy.exc import IntegrityError
from .config import env

md = MetaData()
parts = Table("parts", md, Column("sku", String(20), primary_key=True), Column("price", Float), Column("stock", Integer))
orders = Table("orders", md, Column("id", String(20), primary_key=True), Column("status", String(100)))
tickets = Table("tickets", md, Column("id", String(36), primary_key=True), Column("status", String(20)),
                Column("body", Text), Column("kind", String(20)), Column("draft", Text), Column("flag", String(200)),
                Column("created", Float), Column("decided", Float))
logs = Table("logs", md, Column("id", Integer, primary_key=True), Column("ticket", String(36)), Column("at", String(40)), Column("message", Text))
calls = Table("calls", md, Column("id", Integer, primary_key=True), Column("kind", String(20)), Column("ms", Float),
              Column("tokens_in", Integer), Column("tokens_out", Integer), Column("declined", Integer))
usage = Table("usage", md, Column("day", String(10), primary_key=True), Column("count", Integer))

@lru_cache
def engine():
    e = create_engine(env("DATABASE_URL", "sqlite:///local.db"), pool_pre_ping=True)
    md.create_all(e)
    with e.begin() as c:
        if not c.execute(select(parts)).first():
            c.execute(insert(parts), [{"sku": "PX-200", "price": 640, "stock": 14}, {"sku": "SL-110", "price": 18.5, "stock": 220}])
            c.execute(insert(orders), [{"id": "SO-1042", "status": "shipped"}, {"id": "SO-1057", "status": "in production"}])
    return e

def run(stmt):
    with engine().begin() as c:
        r = c.execute(stmt)
        return [dict(x._mapping) for x in r] if r.returns_rows else r.rowcount

def log(ticket, message):
    run(insert(logs).values(ticket=ticket, at=dt.datetime.now(dt.timezone.utc).isoformat(), message=message))

def take_quota() -> bool:
    """Daily cap on model-backed requests, so a public link cannot run up the bill."""
    day, limit = dt.date.today().isoformat(), int(env("DAILY_LIMIT", "200"))
    try:
        run(insert(usage).values(day=day, count=0))
    except IntegrityError:
        pass
    return run(update(usage).where(usage.c.day == day, usage.c.count < limit).values(count=usage.c.count + 1)) == 1
