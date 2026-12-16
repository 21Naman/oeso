import json

from fastapi.testclient import TestClient

from app import supplier
from app.main import app
from app.store import store

c = TestClient(app)


def setup_function():
    store.reset()
    supplier._sent.clear()


def test_sign_verify_roundtrip_and_tamper():
    body = b'{"a":1}'
    sig = supplier.sign(body, "s3cret")
    assert sig.startswith("sha256=") and supplier.verify(body, "s3cret", sig)
    assert not supplier.verify(b'{"a":2}', "s3cret", sig)
    assert not supplier.verify(body, "other", sig)
    assert not supplier.verify(body, "s3cret", "")


def test_briefs_need_the_api_key(monkeypatch):
    monkeypatch.setenv("SUPPLIER_API_KEY", "k1")
    assert c.get("/api/supplier/briefs").status_code == 401
    assert c.get("/api/supplier/briefs", headers={"X-API-Key": "bad"}).status_code == 401
    r = c.get("/api/supplier/briefs", headers={"X-API-Key": "k1"})
    assert r.status_code == 200 and r.json() and "DEMAND BRIEF" in r.json()[0]["text"]


def test_dev_default_key_only_when_env_unset(monkeypatch):
    monkeypatch.delenv("SUPPLIER_API_KEY", raising=False)
    assert c.get("/api/supplier/briefs", headers={"X-API-Key": supplier.DEV_KEY}).status_code == 200
    monkeypatch.setenv("SUPPLIER_API_KEY", "real")
    assert c.get("/api/supplier/briefs", headers={"X-API-Key": supplier.DEV_KEY}).status_code == 401


def test_lock_posts_signed_webhook(monkeypatch):
    monkeypatch.setenv("SUPPLIER_WEBHOOK_URL", "http://supplier.test/hook")
    monkeypatch.setenv("SUPPLIER_WEBHOOK_SECRET", "whsec")
    seen = []

    class R:
        status_code = 200

    def fake_post(url, content, timeout, headers):
        seen.append((url, content, timeout, headers))
        return R()

    monkeypatch.setattr(supplier.httpx, "post", fake_post)
    monkeypatch.setattr(supplier.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda s: target(*args)})())
    store.commit("HH-01", "oil", 6)
    assert c.post("/api/lock").status_code == 200
    c.post("/api/lock")  # second lock must not resend
    assert len(seen) == 1
    url, body, timeout, headers = seen[0]
    assert url == "http://supplier.test/hook" and timeout
    assert supplier.verify(body, "whsec", headers["X-GM-Signature"])
    d = json.loads(body)
    assert d["event"] == "cycle.locked" and d["purchase_orders"] and "HH-01" not in body.decode()


def test_webhook_failure_is_swallowed(monkeypatch):
    def boom(*a, **k):
        raise supplier.httpx.ConnectError("down")

    monkeypatch.setattr(supplier.httpx, "post", boom)
    assert supplier.deliver({"x": 1}, "http://x.test", "s") is None
