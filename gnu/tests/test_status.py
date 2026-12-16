from __future__ import annotations

import datetime as dt

from gnu import capability, keys, status


def _setup():
    issuer_priv, issuer_pub = keys.new_keypair()
    st = status.build(issuer_priv, seq=5, revoked=["ed25519:bad", "capability:abc"])
    return issuer_priv, issuer_pub, st


def test_status_happy():
    _, pub, st = _setup()
    res = status.verify(st, pub)
    assert res["ok"] and res["seq"] == 5
    assert status.is_revoked(res, "ed25519:bad")
    assert not status.is_revoked(res, "ed25519:good")


def test_revoked_key():
    _, pub, st = _setup()
    res = status.verify(st, pub)
    assert status.is_revoked(res, "ed25519:bad")


def test_stale_status():
    priv, pub = keys.new_keypair()
    old = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=400000)
    st = status.build(priv, seq=1, issued_at=old, ttl_sec=500000)
    assert status.verify(st, pub, max_stale_sec=1000)["reason"] == "stale_status"


def test_status_rollback():
    priv, pub = keys.new_keypair()
    st = status.build(priv, seq=3)
    assert status.verify(st, pub, known_seq=4)["reason"] == "status_rollback"


def test_status_bad_signature():
    priv, _ = keys.new_keypair()
    other = keys.new_keypair()[1]
    st = status.build(priv, seq=1)
    assert status.verify(st, other)["reason"] == "issuer_mismatch"
    st["revoked"].append("ed25519:injected")
    assert status.verify(st, priv.public_key())["reason"] == "bad_signature"


def test_capability_revocation_binding():
    priv, pub = keys.new_keypair()
    cap = capability.issue(priv, subject="ed25519:node", audience="node:A", action="infer")
    res = status.verify(status.build(priv, seq=1, revoked=[cap["issuer"]]), pub)
    assert status.is_revoked(res, cap["issuer"]) is True
