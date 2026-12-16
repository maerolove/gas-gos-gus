from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import invites, keys, manifest, nodes

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(invites, "ROOT", tmp_path / "invites")
    nodes.reset()
    yield


def _tok(level="owner", subject="tester"):
    return client.post("/auth", json={"idp": "web-key", "subject": subject,
                                      "ttl_s": 600, "level": level}).json()["token"]


def test_invite_create_and_join():
    H = {"Authorization": f"Bearer {_tok()}"}
    inv = client.post("/invites", json={"level": "owner", "ttl_sec": 600}, headers=H).json()
    assert inv["code"] and inv["level"] == "owner"

    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id="node:new")
    r = client.post("/join", json={"code": inv["code"], "manifest": m,
                                   "pub": keys.public_b64(pub)})
    assert r.status_code == 200 and r.json()["node"]["node_id"] == "node:new"
    assert r.json()["token"] and r.json()["level"] == "owner"
    assert any(n["node_id"] == "node:new" for n in client.get("/nodes").json()["nodes"])


def test_invite_single_use():
    H = {"Authorization": f"Bearer {_tok()}"}
    code = client.post("/invites", json={"level": "device"}, headers=H).json()["code"]
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id="node:a")
    assert client.post("/join", json={"code": code, "manifest": m,
                                      "pub": keys.public_b64(pub)}).status_code == 200
    m2 = manifest.build(priv, node_id="node:b")
    assert client.post("/join", json={"code": code, "manifest": m2,
                                      "pub": keys.public_b64(pub)}).status_code == 404


def test_invite_expired():
    inv = invites.create("owner", ttl_sec=-5)
    assert invites.peek(inv["code"]) is None


def test_join_bad_signature():
    H = {"Authorization": f"Bearer {_tok()}"}
    code = client.post("/invites", json={}, headers=H).json()["code"]
    priv, _ = keys.new_keypair()
    _, other_pub = keys.new_keypair()
    m = manifest.build(priv, node_id="node:bad")
    assert client.post("/join", json={"code": code, "manifest": m,
                                      "pub": keys.public_b64(other_pub)}).status_code == 400


def test_invite_requires_auth():
    assert client.post("/invites", json={}).status_code == 401
