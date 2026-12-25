"""Server-sent events for agent turns, over a real socket."""
import asyncio
import json
import time

import httpx
import pytest
from sqlalchemy import select

from app.agent import stream as stream_module
from app.config import settings
from app.main import app
from app.models import Order

from mcp_helpers import token_for


def parse(text: str) -> list[tuple[str, dict]]:
    frames = []
    for block in text.split("\n\n"):
        if block.startswith(":") or not block.strip():
            continue
        lines = dict(line.split(": ", 1) for line in block.split("\n") if ": " in line)
        frames.append((lines["event"], json.loads(lines["data"])))
    return frames


def stream(live_url, token, message, session_id=None):
    with httpx.stream("POST", f"{live_url}/api/agent/chat/stream", json={"message": message, "session_id": session_id},
                      headers={"Authorization": f"Bearer {token}"}, timeout=60) as res:
        assert res.status_code == 200 and res.headers["content-type"].startswith("text/event-stream")
        assert res.headers["cache-control"] == "no-cache" and res.headers["x-accel-buffering"] == "no"
        return parse("".join(res.iter_text()))


def orders(db):
    db.expire_all()
    return db.scalars(select(Order)).all()


def test_event_order_and_final_result(live_url, db):
    token = token_for(live_url, city="Mumbai")
    events = stream(live_url, token, "chicken biryani for two")
    names = [e for e, _ in events]
    assert names[0] == "accepted" and names[-2:] == ["result", "done"] and names.count("result") == 1
    assert set(names[1:-2]) == {"status"} and len(names) > 4
    accepted, result = events[0][1], events[-2][1]
    assert accepted["v"] == 1 and accepted["request_id"] == result["request_id"] == events[-1][1]["request_id"]
    response = result["response"]
    assert response["session_id"] == accepted["session_id"] and response["requires_confirmation"] and not orders(db)
    # every status line corresponds to a tool the turn really called, and none is repeated
    messages = [d["message"] for e, d in events if e == "status"]
    assert len(messages) == len(set(messages))
    used = {c["tool"] for c in response["tool_calls"]}
    assert {d["tool"] for e, d in events if e == "status"} <= used
    assert "Checking restaurants..." in messages and "Preparing your order preview..." in messages
    assert "Placing your order..." not in messages


def test_order_success_appears_only_in_the_final_result(live_url, db):
    token = token_for(live_url, city="Mumbai")
    first = stream(live_url, token, "chicken biryani for two")
    sid = first[0][1]["session_id"]
    events = stream(live_url, token, "yes", sid)
    names = [e for e, _ in events]
    status_at = next(i for i, (e, d) in enumerate(events) if e == "status" and d["tool"] == "place_order")
    result_at = names.index("result")
    assert status_at < result_at and "placed" not in json.dumps([d for e, d in events[:result_at]]).lower().replace("placing", "")
    assert events[result_at][1]["response"]["order"]["status"] == "PLACED" and len(orders(db)) == 1


def test_streaming_and_plain_endpoint_agree(live_url):
    token = token_for(live_url, diet="veg", city="Pune")
    plain = httpx.post(f"{live_url}/api/agent/chat", json={"message": "a vegetarian dinner under 350"},
                       headers={"Authorization": f"Bearer {token}"}, timeout=60).json()
    streamed = stream(live_url, token, "a vegetarian dinner under 350")[-2][1]["response"]
    key = lambda r: [(o["dish_id"], o["price_paise"]) for o in r["recommendations"]]
    assert plain["intent"] == streamed["intent"] and key(plain) == key(streamed) and key(plain)


def test_turn_without_tools_streams_no_status(live_url):
    events = stream(live_url, token_for(live_url), "help")
    assert [e for e, _ in events] == ["accepted", "result", "done"]


def test_authentication_and_ownership_are_checked_before_streaming(live_url):
    body = {"message": "help"}
    assert httpx.post(f"{live_url}/api/agent/chat/stream", json=body).status_code == 401
    assert httpx.post(f"{live_url}/api/agent/chat/stream", json=body, headers={"Authorization": "Bearer tg_x"}).status_code == 401
    alice, bob = token_for(live_url), token_for(live_url)
    sid = stream(live_url, alice, "help")[0][1]["session_id"]
    res = httpx.post(f"{live_url}/api/agent/chat/stream", json={"message": "yes", "session_id": sid},
                     headers={"Authorization": f"Bearer {bob}"})
    assert res.status_code == 404 and res.headers["content-type"].startswith("application/json")
    assert httpx.post(f"{live_url}/api/agent/chat/stream", json={"message": ""}, headers={"Authorization": f"Bearer {alice}"}).status_code == 422


def test_unexpected_failure_becomes_a_safe_error_event(live_url, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("secret connection string postgres://user:hunter2@db/prod")
    monkeypatch.setattr(app.state.agent, "handle", boom)
    events = stream(live_url, token_for(live_url), "help")
    names = [e for e, _ in events]
    assert names == ["accepted", "error", "done"] and events[1][1]["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in json.dumps(events) and "Traceback" not in json.dumps(events)


def test_slow_turn_gets_heartbeats_then_a_timeout_error_and_still_completes(live_url, db, monkeypatch):
    finished = []
    real = app.state.agent.handle

    async def slow(*a, **k):
        await asyncio.sleep(1.5)
        r = await real(*a, **k)
        finished.append(r)
        return r
    monkeypatch.setattr(app.state.agent, "handle", slow)
    monkeypatch.setattr(stream_module, "HEARTBEAT_SECONDS", 0.2)
    monkeypatch.setattr(settings, "agent_turn_timeout_seconds", 0.7)
    token = token_for(live_url)
    with httpx.stream("POST", f"{live_url}/api/agent/chat/stream", json={"message": "help"},
                      headers={"Authorization": f"Bearer {token}"}, timeout=30) as res:
        raw = "".join(res.iter_text())
    assert raw.count(": heartbeat") >= 2
    events = parse(raw)
    assert [e for e, _ in events] == ["accepted", "error"] and events[1][1]["code"] == "STREAM_TIMEOUT"
    time.sleep(1.5)
    assert len(finished) == 1  # the turn itself was not cancelled by the timeout


def test_dropped_connection_does_not_cancel_or_repeat_a_placement(live_url, db):
    token = token_for(live_url, city="Mumbai")
    h = {"Authorization": f"Bearer {token}"}
    first = stream(live_url, token, "chicken biryani for two")
    sid = first[0][1]["session_id"]
    with httpx.stream("POST", f"{live_url}/api/agent/chat/stream", json={"message": "yes", "session_id": sid}, headers=h, timeout=30) as res:
        for line in res.iter_lines():
            if line.startswith("event: accepted"):
                break  # the browser vanishes right after the request was accepted
    latest = None
    for _ in range(50):
        got = httpx.get(f"{live_url}/api/agent/sessions/{sid}/latest", headers=h).json()
        if got and got.get("order"):
            latest = got
            break
        time.sleep(0.2)
    assert latest and latest["order"]["status"] == "PLACED"      # it completed on the server
    assert len(orders(db)) == 1                                    # exactly once
    again = stream(live_url, token, "yes", sid)[-2][1]["response"]  # a reconnecting client re-sending "yes"
    assert again["order"] is None and "nothing waiting" in again["message"] and len(orders(db)) == 1


def test_latest_is_read_only_and_private(live_url):
    alice, bob = token_for(live_url), token_for(live_url)
    ha = {"Authorization": f"Bearer {alice}"}
    assert httpx.get(f"{live_url}/api/agent/sessions/nope/latest", headers=ha).status_code == 404
    sid = stream(live_url, alice, "help")[0][1]["session_id"]
    got = httpx.get(f"{live_url}/api/agent/sessions/{sid}/latest", headers=ha).json()
    assert got["intent"] == "help" and got["session_id"] == sid
    assert httpx.get(f"{live_url}/api/agent/sessions/{sid}/latest", headers={"Authorization": f"Bearer {bob}"}).status_code == 404
    assert httpx.get(f"{live_url}/api/agent/sessions/{sid}/latest").status_code == 401
