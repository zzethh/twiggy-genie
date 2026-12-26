"""Persistent sessions on real PostgreSQL: restart recovery, expiry, isolation, concurrency and order safety."""
import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, text

from app.agent.interpret import Interpreter
from app.agent.orchestrator import AgentService
from app.agent.schemas import AgentRequest
from app.agent.state import PgSessionStore, SessionBusy, SessionNotFound
from app.db import SessionLocal
from app.models import AgentSession, AuthToken, Order
from app.security.auth import hash_token

from mcp_helpers import token_for
from test_agent_security import indeterminate


def uid(token: str) -> str:
    with SessionLocal() as s:
        return str(s.scalar(select(AuthToken.user_id).where(AuthToken.token_hash == hash_token(token))))


def service(live_url, **kw) -> AgentService:
    """A fresh 'instance': its own store object and interpreter, sharing only the database."""
    return AgentService(f"{live_url}/mcp", Interpreter(), PgSessionStore(**kw))


def say(svc, owner, token, message, session_id=None):
    return asyncio.run(svc.handle(owner, token, AgentRequest(session_id=session_id, message=message)))


def n_orders(db):
    db.expire_all()
    return len(db.scalars(select(Order)).all())


def test_session_is_stored_and_holds_no_credentials(live_url, db):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    r = say(service(live_url), owner, token, "chicken biryani for two")
    row = db.get(AgentSession, r.session_id)
    assert row is not None and str(row.user_id) == owner and row.state["pending"]["confirmation_id"]
    assert row.version == 1 and row.expires_at > datetime.now(timezone.utc) and row.lease_id is None
    assert token not in str(row.state) and token not in str(row.last_response) and "Bearer" not in str(row.state)
    assert row.last_response["message"] == r.message and [t[0] for t in row.state["turns"]] == ["user", "assistant"]


def test_a_new_instance_continues_the_conversation_after_a_restart(live_url, db):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    a = service(live_url)
    first = say(a, owner, token, "chicken biryani for two")
    assert n_orders(db) == 0 and first.requires_confirmation
    del a  # "restart": every in-memory object is gone, only PostgreSQL remains
    b = service(live_url)
    assert b.store.peek(first.session_id, owner).last_response.message == first.message  # recovery
    done = say(b, owner, token, "yes", first.session_id)  # the preview survived, and so did the consent rules
    assert done.order and n_orders(db) == 1
    again = say(service(live_url), owner, token, "yes", first.session_id)
    assert not again.order and n_orders(db) == 1 and "nothing waiting" in again.message.lower()


def test_constraints_and_allergen_uncertainty_persist_across_restart(live_url):
    token = token_for(live_url, city="Pune", diet="veg", allergens=["sesame"])
    owner = uid(token)
    r1 = say(service(live_url), owner, token, "vegetarian dinner under 350 without dairy")
    r2 = say(service(live_url), owner, token, "show cheaper options", r1.session_id)  # a different instance remembers the filters
    c = service(live_url).store.peek(r1.session_id, owner).constraints
    assert c.veg_only and 0 < c.max_price_paise < 35000 and "dairy" in c.avoid_allergens  # "cheaper" tightened the 350 budget
    assert any("sesame" in w for w in r2.warnings) or any("sesame" in w for w in r1.warnings)  # unverified allergen stays flagged


def test_expiry_cleanup_and_retention(live_url, db):
    token = token_for(live_url)
    owner = uid(token)
    svc = service(live_url, ttl_seconds=1800, retention_seconds=3600)
    first = say(svc, owner, token, "help")
    row = db.get(AgentSession, first.session_id)
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db.commit()
    with pytest.raises(SessionNotFound):
        svc.store.peek(first.session_id, owner)  # expired is invisible at once
    again = say(svc, owner, token, "help", first.session_id)
    assert again.session_id != first.session_id and "expired" in again.warnings[0]
    assert svc.store.cleanup() == 0  # expired, but inside the retention window
    db.expire_all()
    db.get(AgentSession, first.session_id).expires_at = datetime.now(timezone.utc) - timedelta(seconds=7200)
    db.commit()
    assert svc.store.cleanup() == 1
    db.expire_all()
    assert db.get(AgentSession, first.session_id) is None


def test_expiry_slides_with_use(live_url, db):
    token = token_for(live_url)
    owner = uid(token)
    svc = service(live_url, ttl_seconds=600)
    r = say(svc, owner, token, "help")
    row = db.get(AgentSession, r.session_id)
    row.expires_at = datetime.now(timezone.utc) + timedelta(seconds=30)
    db.commit()
    say(svc, owner, token, "help", r.session_id)
    db.expire_all()
    assert db.get(AgentSession, r.session_id).expires_at > datetime.now(timezone.utc) + timedelta(seconds=300)


def test_users_cannot_see_or_use_each_others_sessions(live_url, db):
    t1, t2 = token_for(live_url, city="Mumbai"), token_for(live_url, city="Mumbai")
    u1, u2 = uid(t1), uid(t2)
    svc = service(live_url)
    r = say(svc, u1, t1, "chicken biryani for two")
    with pytest.raises(SessionNotFound):
        svc.store.peek(r.session_id, u2)
    with pytest.raises(SessionNotFound):
        say(svc, u2, t2, "yes", r.session_id)
    for path, method in ((f"/api/agent/sessions/{r.session_id}/latest", "GET"), ("/api/agent/chat", "POST")):
        res = httpx.request(method, f"{live_url}{path}", headers={"Authorization": f"Bearer {t2}"},
                            json={"message": "yes", "session_id": r.session_id} if method == "POST" else None)
        assert res.status_code == 404 and res.json()["error"]["code"] == "SESSION_NOT_FOUND"
        assert httpx.request(method, f"{live_url}{path}", json={"message": "x"} if method == "POST" else None).status_code == 401
    assert n_orders(db) == 0
    assert say(svc, u1, t1, "yes", r.session_id).order  # the owner is unaffected


def test_two_instances_confirming_at_once_place_exactly_one_order(live_url, db):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    seed = say(service(live_url), owner, token, "chicken biryani for two")

    async def race():
        a, b = service(live_url), service(live_url)
        reqs = [AgentRequest(session_id=seed.session_id, message="yes")] * 2
        return await asyncio.gather(a.handle(owner, token, reqs[0]), b.handle(owner, token, reqs[1]))

    results = asyncio.run(race())
    assert n_orders(db) == 1 and sum(1 for r in results if r.order) == 1
    assert sum(any(t.tool == "place_order" for t in r.tool_calls) for r in results) == 1  # the loser never even called it


def test_concurrent_messages_are_serialised_and_state_stays_consistent(live_url, db):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    seed = say(service(live_url), owner, token, "chicken biryani for two")
    before = db.get(AgentSession, seed.session_id).version

    async def race():
        a, b = service(live_url), service(live_url)
        return await asyncio.gather(a.handle(owner, token, AgentRequest(session_id=seed.session_id, message="make it three")),
                                    b.handle(owner, token, AgentRequest(session_id=seed.session_id, message="make it four")))

    asyncio.run(race())
    db.expire_all()
    row = db.get(AgentSession, seed.session_id)
    assert row.version == before + 2 and row.lease_id is None
    assert n_orders(db) == 0
    final = row.last_response["order_preview"]["items"][0]["quantity"]
    assert final in (3, 4) and row.state["pending"] is not None


def test_a_busy_conversation_reports_busy_instead_of_running_twice(live_url, db):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    svc = service(live_url, wait_seconds=0.3)
    seed = say(svc, owner, token, "chicken biryani for two")
    assert svc.store._acquire(seed.session_id, "someone-else")  # another instance is mid-turn
    with pytest.raises(SessionBusy):
        say(svc, owner, token, "yes", seed.session_id)
    res = httpx.post(f"{live_url}/api/agent/chat", json={"message": "yes", "session_id": seed.session_id},
                     headers={"Authorization": f"Bearer {token}"}, timeout=60)
    assert n_orders(db) == 0
    db.execute(text("UPDATE agent_sessions SET lease_until = now() - interval '1 second'"))  # a crashed holder is overtaken
    db.commit()
    assert say(svc, owner, token, "yes", seed.session_id).order and n_orders(db) == 1
    assert res.status_code in (200, 409)


def test_reconnecting_never_places_or_repeats_an_order(live_url, db):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    svc = service(live_url)
    r = say(svc, owner, token, "chicken biryani for two")
    done = say(svc, owner, token, "yes", r.session_id)
    assert done.order and n_orders(db) == 1
    latest = httpx.get(f"{live_url}/api/agent/sessions/{r.session_id}/latest", headers={"Authorization": f"Bearer {token}"}).json()
    assert latest["order"]["order_id"] == done.order["order_id"] and latest["request_id"] == done.request_id
    for _ in range(3):
        httpx.get(f"{live_url}/api/agent/sessions/{r.session_id}/latest", headers={"Authorization": f"Bearer {token}"})
    assert n_orders(db) == 1


def test_unknown_placement_is_reconciled_after_a_restart_and_never_retried(live_url, db, monkeypatch):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    r = say(service(live_url), owner, token, "chicken biryani for two")
    indeterminate(monkeypatch, True, live_url, token)  # the answer is lost, but the order went through
    done = say(service(live_url), owner, token, "yes", r.session_id)
    assert done.order and "did go through" in done.message and n_orders(db) == 1
    assert [t.tool for t in done.tool_calls].count("place_order") == 1
    row = db.get(AgentSession, r.session_id)
    db.expire(row)
    assert row.state["pending"] is None and row.state["last_order_id"] == done.order["order_id"]
    monkeypatch.undo()
    assert not say(service(live_url), owner, token, "yes", r.session_id).order and n_orders(db) == 1


def test_a_lost_answer_for_an_order_that_never_arrived_is_not_retried_even_after_restart(live_url, db, monkeypatch):
    token = token_for(live_url, city="Mumbai")
    owner = uid(token)
    r = say(service(live_url), owner, token, "chicken biryani for two")
    indeterminate(monkeypatch, False, live_url, token)
    done = say(service(live_url), owner, token, "yes", r.session_id)
    assert not done.order and "haven't tried again" in done.message and n_orders(db) == 0
    monkeypatch.undo()
    again = say(service(live_url), owner, token, "yes", r.session_id)  # the used confirmation is gone: a later yes is not a replay
    assert not again.order and "nothing waiting" in again.message.lower() and not again.tool_calls and n_orders(db) == 0


def test_large_and_over_budget_orders_still_need_a_second_confirmation_across_restarts(live_url, db):
    token = token_for(live_url, city="Mumbai", diet="veg", budget=400)
    owner = uid(token)
    r = say(service(live_url), owner, token, "order 12 paneer biryanis for the office")
    assert r.pending_confirmation["stage"] == "first" and r.pending_confirmation["requires_second"]
    s1 = say(service(live_url), owner, token, "yes", r.session_id)  # a different instance
    assert not s1.order and s1.pending_confirmation["stage"] == "second" and n_orders(db) == 0
    s2 = say(service(live_url), owner, token, "ok sounds good", r.session_id)
    assert not s2.order and n_orders(db) == 0
    s3 = say(service(live_url), owner, token, "yes", r.session_id)
    assert s3.order and n_orders(db) == 1


def test_deleting_a_user_deletes_their_sessions(live_url, db):
    token = token_for(live_url)
    owner = uid(token)
    r = say(service(live_url), owner, token, "help")
    db.execute(text("DELETE FROM users WHERE id = :i"), {"i": int(owner)})
    db.commit()
    assert db.get(AgentSession, r.session_id) is None
