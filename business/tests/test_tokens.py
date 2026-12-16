from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import ownership

client = TestClient(app)


@pytest.fixture(autouse=True)
def tmp_tokens(tmp_path, monkeypatch):
    monkeypatch.setattr(ownership, "ROOT", tmp_path / "tokens")
    yield


def _tok():
    return client.post("/auth", json={"idp": "web-key", "subject": "tester",
                                      "ttl_s": 600, "level": "owner"}).json()["token"]


def test_mint_and_get():
    H = {"Authorization": f"Bearer {_tok()}"}
    r = client.post("/tokens", json={"digest": "sha256:" + "a" * 64, "owner": "alice"}, headers=H)
    assert r.status_code == 200
    t = r.json()
    assert t["owner"] == "alice" and t["seq"] == 1 and len(t["history"]) == 1
    assert client.get(f"/tokens/{t['token']}").json()["owner"] == "alice"


def test_transfer_chain():
    H = {"Authorization": f"Bearer {_tok()}"}
    t = client.post("/tokens", json={"digest": "b" * 64, "owner": "alice"}, headers=H).json()
    r1 = client.post(f"/tokens/{t['token']}/transfer", json={"owner": "bob"}, headers=H)
    assert r1.status_code == 200 and r1.json()["owner"] == "bob" and r1.json()["seq"] == 2
    r2 = client.post(f"/tokens/{t['token']}/transfer", json={"owner": "carol"}, headers=H)
    assert r2.json()["seq"] == 3
    hist = r2.json()["history"]
    assert [h["owner"] for h in hist] == ["alice", "bob", "carol"]
    assert hist[1]["prev_sig"] == hist[0]["sig"] and hist[2]["prev_sig"] == hist[1]["sig"]


def test_verify_chain():
    import business.app as app_mod
    t = ownership.mint(app_mod.NODE_PRIV, "c" * 64, "alice")
    ownership.transfer(app_mod.NODE_PRIV, t["token"], "bob")
    res = ownership.verify(ownership.get(t["token"]), app_mod.NODE_PUB)
    assert res == {"ok": True, "owner": "bob", "seq": 2}
    bad = ownership.get(t["token"])
    bad["history"][0]["owner"] = "mallory"
    assert ownership.verify(bad, app_mod.NODE_PUB)["reason"].startswith("bad_sig")


def test_transfer_unknown():
    H = {"Authorization": f"Bearer {_tok()}"}
    assert client.post("/tokens/tok:nope/transfer", json={"owner": "x"}, headers=H).status_code == 404


def test_mint_requires_auth():
    assert client.post("/tokens", json={"digest": "d" * 64, "owner": "x"}).status_code == 401
