from __future__ import annotations

import datetime as dt

import pytest

from gnu import capability, deed, keys, manifest


@pytest.fixture()
def kp():
    return keys.new_keypair()


def test_happy_path(kp):
    priv, pub = kp
    m = manifest.build(priv, models=[{"id": "qwen3-0.6b", "sha256": "aa"}])
    assert manifest.verify(m, pub)

    cap = capability.issue(priv, subject="ed25519:user", audience=m["node_id"], action="summarize",
                           limits={"max_tokens": 128})
    assert capability.verify(cap, pub, audience=m["node_id"])["ok"]

    d = deed.build(priv, capability=cap, input_text="hello", output_text="world")
    assert deed.verify(d, pub, capability=cap, input_text="hello", output_text="world")["ok"]


def test_expired(kp):
    priv, pub = kp
    cap = capability.issue(priv, subject="s", audience="a", action="infer", ttl_sec=-5)
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=10)
    assert capability.verify(cap, pub, now=later)["reason"] == "expired"


def test_not_yet_valid(kp):
    priv, pub = kp
    cap = capability.issue(priv, subject="s", audience="a", action="infer")
    early = dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)
    assert capability.verify(cap, pub, now=early)["reason"] == "not_yet_valid"


def test_replay(kp):
    priv, pub = kp
    cap = capability.issue(priv, subject="s", audience="a", action="infer")
    seen = {cap["nonce"]}
    assert capability.verify(cap, pub, seen_nonces=seen)["reason"] == "replay"


def test_wrong_audience(kp):
    priv, pub = kp
    cap = capability.issue(priv, subject="s", audience="node-A", action="infer")
    assert capability.verify(cap, pub, audience="node-B")["reason"] == "wrong_audience"


def test_wider_child(kp):
    priv, pub = kp
    parent = capability.issue(priv, subject="s", audience="a", action="infer", limits={"max_tokens": 100})
    child = capability.issue(priv, subject="s", audience="a", action="infer",
                             limits={"max_tokens": 500}, parent=parent)
    assert capability.verify(child, pub, parent=parent)["reason"] == "wider_than_parent"


def test_issuer_mismatch(kp):
    priv, _ = kp
    other = keys.new_keypair()[1]
    cap = capability.issue(priv, subject="s", audience="a", action="infer")
    assert capability.verify(cap, other)["reason"] == "issuer_mismatch"


def test_manifest_tampered(kp):
    priv, pub = kp
    m = manifest.build(priv, mem_mb=1024)
    m["mem_mb"] = 65536
    assert manifest.verify(m, pub) is False


def test_bad_signature_and_alg(kp):
    priv, pub = kp
    cap = capability.issue(priv, subject="s", audience="a", action="infer")
    cap["alg"] = {"sig": "gost2012_256"}
    assert capability.verify(cap, pub)["reason"] == "bad_version_or_alg"

    cap2 = capability.issue(priv, subject="s", audience="a", action="infer")
    cap2["sig"] = "AAAA"
    assert capability.verify(cap2, pub)["reason"] == "bad_signature"
