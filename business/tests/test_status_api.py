from __future__ import annotations

from fastapi.testclient import TestClient

from business.app import app
from gnu import keys, status

client = TestClient(app)


def test_status_issued_and_verified():
    st = client.get("/status").json()
    r = client.post("/status/verify", json={"status": st, "max_stale_sec": 259200})
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_status_rollback_rejected():
    st = client.get("/status").json()
    r = client.post("/status/verify", json={"status": st, "known_seq": 99})
    assert r.status_code == 400
    assert r.json()["reason"] == "status_rollback"


def test_status_foreign_signature_rejected():
    st = client.get("/status").json()
    priv, _ = keys.new_keypair()
    foreign = status.build(priv, seq=1, revoked=["ed25519:x"])
    r = client.post("/status/verify", json={"status": foreign})
    assert r.status_code == 400
    assert r.json()["reason"] == "issuer_mismatch"


def test_deed_rejects_revoked_executor():
    from business import app as app_mod

    st = status.build(app_mod.NODE_PRIV, seq=2, revoked=[app_mod.NODE_ID])
    owner_priv, _ = keys.new_keypair()
    cap = capability_issue(owner_priv, app_mod.NODE_ID)
    r = client.post("/deed", json={"capability": cap, "input_text": "a", "output_text": "b", "status": st})
    assert r.status_code == 400
    assert "executor_revoked" in r.text


def test_deed_rejects_stale_status():
    import datetime as dt

    from business import app as app_mod

    old = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=400000)
    st = status.build(app_mod.NODE_PRIV, seq=3, issued_at=old, ttl_sec=500000)
    owner_priv, _ = keys.new_keypair()
    cap = capability_issue(owner_priv, app_mod.NODE_ID)
    r = client.post("/deed", json={"capability": cap, "input_text": "a", "output_text": "b", "status": st})
    assert r.status_code == 400
    assert "stale_status" in r.text


def capability_issue(priv, node_id):
    from gnu import capability

    return capability.issue(priv, subject="ed25519:owner", audience=node_id, action="summarize")
