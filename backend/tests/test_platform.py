"""Rate limiting, CORS, cities and SPA serving."""
import time

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.ratelimit import SlidingWindow, limiter
from app.spa import mount_spa

from mcp_helpers import token_for


@pytest.fixture(autouse=True)
def fresh_limiter():
    limiter.reset()
    yield
    limiter.reset()


def chat(live_url, token, message="help", path="/api/agent/chat"):
    return httpx.post(f"{live_url}{path}", json={"message": message}, headers={"Authorization": f"Bearer {token}"}, timeout=30)


def test_sliding_window_unit():
    w = SlidingWindow()
    assert [w.check("k", 3, 0.3) for _ in range(3)] == [None, None, None]
    wait = w.check("k", 3, 0.3)
    assert wait is not None and 0 < wait <= 0.3
    assert w.check("other", 3, 0.3) is None  # keys are independent
    time.sleep(0.35)
    assert w.check("k", 3, 0.3) is None  # window slid
    assert all(w.check("z", 0, 1) is None for _ in range(50))  # 0 disables


def test_agent_limit_is_per_user_with_retry_info(live_url, monkeypatch):
    monkeypatch.setattr(settings, "agent_rate_limit_requests", 3)
    alice, bob = token_for(live_url), token_for(live_url)
    assert [chat(live_url, alice).status_code for _ in range(3)] == [200, 200, 200]
    blocked = chat(live_url, alice)
    assert blocked.status_code == 429 and blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert blocked.json()["error"]["details"]["retry_after_seconds"] >= 1
    assert chat(live_url, bob).status_code == 200  # alice's limit never blocks bob
    assert chat(live_url, alice, path="/api/agent/chat/stream").status_code == 429  # the stream endpoint shares the budget


def test_other_endpoints_are_not_throttled_by_the_agent_limit(live_url, monkeypatch):
    monkeypatch.setattr(settings, "agent_rate_limit_requests", 1)
    token = token_for(live_url)
    chat(live_url, token)
    assert chat(live_url, token).status_code == 429
    h = {"Authorization": f"Bearer {token}"}
    assert httpx.get(f"{live_url}/api/cart", headers=h).status_code == 200
    assert httpx.get(f"{live_url}/api/restaurants", headers=h).status_code == 200


def test_signup_and_login_are_limited_per_address_while_the_suite_runs_with_a_high_demo_token_limit(live_url, monkeypatch):
    monkeypatch.setattr(settings, "auth_rate_limit_requests", 3)
    body = lambda i: {"email": f"u{i}@example.com", "password": "password123", "city": "Pune"}
    codes = [httpx.post(f"{live_url}/api/auth/signup", json=body(i)).status_code for i in range(5)]
    assert codes == [201, 201, 201, 429, 429]
    assert httpx.post(f"{live_url}/api/auth/login", json={"email": "u0@example.com", "password": "password123"}).status_code == 429
    for _ in range(10):  # the demo-token endpoint has its own, separate limit (see test_security_hardening)
        assert httpx.post(f"{live_url}/api/eval/token", json={"city": "Pune", "diet": "veg", "allergens": []}).status_code == 200


def test_forwarded_for_header_cannot_dodge_the_limit(monkeypatch):
    """The app keys on the socket peer. (uvicorn may rewrite the peer from X-Forwarded-For, but only for the addresses in
    --forwarded-allow-ips, 127.0.0.1 by default; run without --proxy-headers unless a trusted proxy sets the header.)"""
    monkeypatch.setattr(settings, "auth_rate_limit_requests", 2)
    client = TestClient(app)
    codes = [client.post("/api/auth/login", json={"email": "a@b.co", "password": "whatever1"},
                         headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(4)]
    assert codes == [401, 401, 429, 429]


def test_cities_endpoint(live_url):
    data = httpx.get(f"{live_url}/api/cities").json()
    assert data["cities"] == ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]
    assert "Chinese" in data["cuisines"] and len(data["cuisines"]) == 8
    assert data["diets"] == ["veg", "jain", "eggetarian", "nonveg"] and "peanut" in data["allergens"]


def test_cors_allows_only_configured_origins(live_url):
    ok = httpx.options(f"{live_url}/api/agent/chat", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                                                              "Access-Control-Request-Headers": "authorization,content-type"})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in ok.headers
    bad = httpx.options(f"{live_url}/api/agent/chat", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers
    assert httpx.get(f"{live_url}/api/cities", headers={"Origin": "https://evil.example"}).headers.get("access-control-allow-origin") is None


def test_spa_serving(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "assets" / "a.js").write_text("console.log(1)")
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("top secret")
    small = FastAPI()

    @small.get("/api/ping")
    def ping():
        return {"pong": True}
    assert mount_spa(small, tmp_path) is True
    c = TestClient(small)
    assert c.get("/").text == "<html>app</html>" and c.get("/restaurants/R001").text == "<html>app</html>"  # client-side routes
    assert c.get("/assets/a.js").text == "console.log(1)"
    assert c.get("/api/ping").json() == {"pong": True}
    for bad in ("/api/nope", "/mcp", "/mcp/x"):
        assert c.get(bad).status_code == 404 and c.get(bad).json()["error"]["code"] == "NOT_FOUND", bad
    assert c.post("/anything").status_code == 404 and c.post("/anything").json()["error"]["code"] == "NOT_FOUND"  # not 405
    assert c.post("/api/ping").status_code == 405 and c.post("/api/ping").json() == {"detail": "Method Not Allowed"}  # other errors untouched
    assert "top secret" not in c.get("/..%2fsecret.txt").text and "top secret" not in c.get("/assets/../../secret.txt").text
    assert mount_spa(FastAPI(), tmp_path / "missing") is False
