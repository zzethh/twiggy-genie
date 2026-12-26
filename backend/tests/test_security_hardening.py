"""Phase 6 security: token expiry, demo endpoint gating, trusted proxies, headers, CORS, redaction, authorization matrix, fail-closed config."""
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import main
from app.clientip import client_ip
from app.config import Settings, settings
from app.db import engine
from app.main import app, validate_production
from app.observability import redact
from app.ratelimit import limiter

from mcp_helpers import token_for


def fake_request(peer: str | None, xff: str | None = None):
    class R:
        client = type("C", (), {"host": peer})() if peer else None
        headers = {"x-forwarded-for": xff} if xff is not None else {}
    return R()


# ---- demo endpoint ---------------------------------------------------------------------------------------------
def test_demo_token_endpoint_is_off_by_default_and_fails_closed(monkeypatch):
    assert Settings.model_fields["eval_token_enabled"].default is False
    monkeypatch.setattr(settings, "eval_token_enabled", False)
    c = TestClient(app)
    res = c.post("/api/eval/token", json={"city": "Pune"})
    assert res.status_code == 404
    assert c.get("/api/cities").json()["eval_token_enabled"] is False
    monkeypatch.setattr(settings, "eval_token_enabled", True)
    assert c.post("/api/eval/token", json={"city": "Pune"}).status_code == 200


def test_demo_token_endpoint_is_rate_limited_per_client(monkeypatch):
    monkeypatch.setattr(settings, "eval_token_rate_limit_requests", 3)
    limiter.reset()
    c = TestClient(app)
    codes = [c.post("/api/eval/token", json={"city": "Pune"}).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    limiter.reset()


# ---- token expiry ------------------------------------------------------------------------------------------------
def expire(db, token, delta):
    from app.security.auth import hash_token
    db.execute(text("UPDATE auth_tokens SET expires_at = :t WHERE token_hash = :h"),
               {"t": datetime.now(timezone.utc) + delta, "h": hash_token(token)})
    db.commit()


def test_expired_tokens_are_rejected_on_rest_and_mcp_and_valid_ones_work(live_url, db):
    token = token_for(live_url)
    h = {"Authorization": f"Bearer {token}"}
    mcp_init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                                                              "clientInfo": {"name": "t", "version": "1"}}}
    mcp_h = {**h, "Accept": "application/json, text/event-stream"}
    assert httpx.get(f"{live_url}/api/me", headers=h).status_code == 200
    assert httpx.post(f"{live_url}/mcp", json=mcp_init, headers=mcp_h).status_code == 200
    expire(db, token, timedelta(seconds=-1))
    r = httpx.get(f"{live_url}/api/me", headers=h)
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_TOKEN"
    assert httpx.post(f"{live_url}/mcp", json=mcp_init, headers=mcp_h).status_code == 401
    assert httpx.post(f"{live_url}/api/agent/chat", json={"message": "hi"}, headers=h).status_code == 401
    expire(db, token, timedelta(hours=1))
    assert httpx.get(f"{live_url}/api/me", headers=h).status_code == 200


def test_new_tokens_get_an_expiry_from_settings(db, monkeypatch):
    c = TestClient(app)
    monkeypatch.setattr(settings, "eval_token_ttl_seconds", 120)
    t = c.post("/api/eval/token", json={"city": "Pune"}).json()["token"]
    from app.security.auth import hash_token
    exp = db.scalar(text("SELECT expires_at FROM auth_tokens WHERE token_hash = :h"), {"h": hash_token(t)})
    assert timedelta(seconds=60) < exp - datetime.now(timezone.utc) <= timedelta(seconds=121)
    r = c.post("/api/auth/signup", json={"email": "ttl@example.com", "password": "correct horse battery", "city": "Pune"})
    assert r.status_code in (200, 201)
    login_token = r.json()["token"]
    exp = db.scalar(text("SELECT expires_at FROM auth_tokens WHERE token_hash = :h"), {"h": hash_token(login_token)})
    assert exp - datetime.now(timezone.utc) > timedelta(days=6)


# ---- trusted proxies ---------------------------------------------------------------------------------------------
def test_forwarded_headers_are_ignored_unless_the_peer_is_a_trusted_proxy():
    assert client_ip(fake_request("203.0.113.9", "1.2.3.4"), trusted="") == "203.0.113.9"
    assert client_ip(fake_request("203.0.113.9", "1.2.3.4"), trusted="10.0.0.0/8") == "203.0.113.9"  # peer not trusted: spoof ignored
    assert client_ip(fake_request("10.0.0.5", "198.51.100.7"), trusted="10.0.0.0/8") == "198.51.100.7"
    assert client_ip(fake_request("10.0.0.5"), trusted="10.0.0.0/8") == "10.0.0.5"  # no header: the proxy itself


def test_a_client_cannot_inject_a_fake_address_through_a_trusted_proxy():
    # the proxy appended the real address on the right; the invented left-most entry is never reached
    assert client_ip(fake_request("10.0.0.5", "6.6.6.6, 198.51.100.7"), trusted="10.0.0.0/8") == "198.51.100.7"
    assert client_ip(fake_request("10.0.0.5", "6.6.6.6, 198.51.100.7, 10.0.0.9"), trusted="10.0.0.0/8") == "198.51.100.7"  # two proxy hops
    assert client_ip(fake_request("10.0.0.5", "garbage, 10.0.0.9"), trusted="10.0.0.0/8") == "10.0.0.5"
    assert client_ip(fake_request("fd00::5", "2001:db8::7"), trusted="fd00::/8") == "2001:db8::7"
    assert client_ip(fake_request(None, "1.1.1.1"), trusted="10.0.0.0/8") == "unknown"


def test_trusted_proxies_must_parse():
    with pytest.raises(ValueError):
        client_ip(fake_request("10.0.0.5"), trusted="10.0.0.0/8, not-a-network")


def test_auth_rate_limit_is_per_real_client_behind_the_proxy_and_per_peer_when_direct(monkeypatch):
    monkeypatch.setattr(settings, "auth_rate_limit_requests", 2)
    monkeypatch.setattr(settings, "trusted_proxies", "172.28.0.10/32")
    limiter.reset()
    body = {"email": "nobody@example.com", "password": "wrong password"}

    def attempt(peer, xff=None):
        c = TestClient(app, client=(peer, 5000))
        return c.post("/api/auth/login", json=body, headers={"X-Forwarded-For": xff} if xff else {}).status_code

    proxy = "172.28.0.10"
    # two different real users behind Caddy each get their own budget
    assert [attempt(proxy, "198.51.100.1") for _ in range(3)] == [401, 401, 429]
    assert [attempt(proxy, "198.51.100.2") for _ in range(2)] == [401, 401]
    # someone reaching the app directly (not through the proxy) cannot rotate spoofed addresses to escape the limit
    assert [attempt("203.0.113.50", f"9.9.9.{i}") for i in range(4)] == [401, 401, 429, 429]
    # and cannot use the proxy's budget or anyone else's
    assert attempt("203.0.113.51", "198.51.100.1") == 401
    limiter.reset()


# ---- headers, CORS ------------------------------------------------------------------------------------------------
def test_security_headers_and_request_ids():
    c = TestClient(app)
    r = c.get("/api/cities", headers={"X-Request-ID": "abc12345-good"})
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer" and r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"] and "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-request-id"] == "abc12345-good"
    assert c.get("/api/cities", headers={"X-Request-ID": "x\ninjected"}).headers["x-request-id"] != "x\ninjected"
    assert "content-security-policy" not in c.get("/docs").headers  # Swagger UI loads its assets from a CDN


def test_hsts_only_when_the_request_came_over_https():
    c = TestClient(app)
    assert "strict-transport-security" not in c.get("/api/cities").headers
    assert c.get("/api/cities", headers={"X-Forwarded-Proto": "https"}).headers["strict-transport-security"] == "max-age=31536000"
    assert "strict-transport-security" not in c.get("/api/cities", headers={"X-Forwarded-Proto": "http"}).headers
    assert TestClient(app, base_url="https://testserver").get("/api/cities").headers["strict-transport-security"].startswith("max-age=")


def test_cors_allows_only_listed_origins_and_never_credentials():
    c = TestClient(app)
    ok = c.get("/api/cities", headers={"Origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-credentials" not in ok.headers
    bad = c.get("/api/cities", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
    pre = c.options("/api/agent/chat", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers


# ---- authorization matrix -----------------------------------------------------------------------------------------
PUBLIC = {("POST", "/api/auth/signup"), ("POST", "/api/auth/login"), ("POST", "/api/eval/token"), ("GET", "/api/cities")}


def test_every_api_route_requires_a_token_except_the_documented_public_ones():
    c = TestClient(app)
    checked = []
    for path, methods in app.openapi()["paths"].items():
        if not path.startswith("/api"):
            continue
        for method in methods:
            if (method.upper(), path) in PUBLIC:
                continue
            url = path.replace("{", "").replace("}", "")  # path parameters become literal text
            res = c.request(method.upper(), url, json={})
            checked.append((method, path, res.status_code))
            assert res.status_code == 401, (method, path, res.status_code)
    assert len(checked) >= 15


def test_garbage_and_foreign_credentials_are_401_not_500():
    c = TestClient(app)
    for header in ("Bearer ", "Bearer x", "Basic abc", "bearer tg_" + "a" * 43, "Bearer " + "é" * 10):
        try:
            res = c.get("/api/me", headers={"Authorization": header})
        except UnicodeEncodeError:
            continue
        assert res.status_code == 401


# ---- fail closed ---------------------------------------------------------------------------------------------------
def good(**kw):
    base = {"app_env": "production", "database_url": "postgresql://x/y", "cors_allowed_origins": "https://app.example.com"}
    return Settings(_env_file=None, **{**base, **kw})


def test_production_refuses_unsafe_or_missing_configuration():
    validate_production(good())
    for bad, why in [(Settings(_env_file=None, app_env="production", database_url=""), "DATABASE_URL"),
                     (good(cors_allowed_origins="*"), "CORS"),
                     (good(trusted_proxies="nonsense"), "TRUSTED_PROXIES"),
                     (good(agent_session_store="memory"), "AGENT_SESSION_STORE"),
                     (good(token_ttl_seconds=0), "TTL")]:
        with pytest.raises(RuntimeError, match=why):
            validate_production(bad)


# ---- logging ---------------------------------------------------------------------------------------------------------
def test_redaction_patterns():
    for raw in ("Authorization: Bearer tg_abcDEF123456789xyz", "token=tg_abcdefghijklmnop", 'password": "hunter2hunter2"', "mail me at a.b@x.org",
                "GET /api/dishes?q=chicken%20biryani&city=Pune", "api_key=sk-12345678901234567890"):
        out = redact(raw)
        assert not any(s in out for s in ("tg_abcDEF", "tg_abcdefgh", "hunter2", "a.b@x.org", "chicken", "sk-1234")), out


def test_logs_never_contain_tokens_messages_or_search_text(live_url, caplog):
    caplog.set_level(logging.DEBUG)
    token = token_for(live_url, city="Mumbai")
    secret_msg = "zzqx-unique-secret-phrase biryani for two"
    h = {"Authorization": f"Bearer {token}"}
    httpx.post(f"{live_url}/api/agent/chat", json={"message": secret_msg}, headers=h, timeout=60)
    httpx.get(f"{live_url}/api/dishes", params={"q": "zzqx-search-secret"}, headers=h)
    httpx.get(f"{live_url}/api/me", headers={"Authorization": "Bearer tg_wrongwrongwrongwrongwrong"})
    from app.observability import RedactingFilter
    f = RedactingFilter()
    lines = []
    for rec in caplog.records:
        f.filter(rec)  # caplog sits before the app handler; apply the same filter the app's handler uses
        lines.append(rec.getMessage() + " " + str(getattr(rec, "fields", "")))
    dump = "\n".join(lines)
    assert dump and token not in dump and "zzqx" not in dump and "wrongwrong" not in dump and "Bearer tg_" not in dump
    assert "event=http_request" in dump and "route" in dump


# ---- health ------------------------------------------------------------------------------------------------------------
def test_health_endpoints_leak_nothing_and_readiness_reports_a_database_outage(monkeypatch):
    c = TestClient(app)
    assert c.get("/health/live").json() == {"status": "ok"} and c.get("/health/ready").json() == {"status": "ready"}

    def broken(*a, **k):
        raise RuntimeError("password=supersecret host=db.internal")
    monkeypatch.setattr(main.engine, "connect", broken)
    res = c.get("/health/ready")
    assert res.status_code == 503 and res.json() == {"status": "not_ready"} and "supersecret" not in res.text
    assert c.get("/health/live").status_code == 200  # liveness does not depend on the database
