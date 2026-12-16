from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import classifier, nodes

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(classifier, "ROOT", tmp_path / "clf")
    import business.app as app_mod
    app_mod.CLF = classifier.Tier0()
    nodes.reset()
    yield


def _token():
    return client.post("/auth", json={"idp": "web-key", "subject": "tester",
                                      "ttl_s": 600, "level": "owner"}).json()["token"]


def _node(name="pc-int"):
    from gnu import keys, manifest
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id=f"node:{name}")
    client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)})
    return f"node:{name}"


def test_task_gets_intent(monkeypatch):
    import business.app as app_mod
    monkeypatch.setattr(app_mod.router_mod, "route",
                        lambda text, clf: {"label": "devops", "source": "tier0", "margin": 0.9})
    H = {"Authorization": f"Bearer {_token()}"}
    t = client.post("/tasks", json={"kind": "echo", "payload": "x", "text": "контейнер упал"}, headers=H).json()
    assert t["intent"] == "devops" and t["intent_source"] == "tier0"
    assert t["intent_margin"] == 0.9

    saved = [x for x in client.get("/tasks").json()["tasks"] if x["id"] == t["id"]][0]
    assert saved["intent"] == "devops"


def test_task_without_text_has_no_intent():
    H = {"Authorization": f"Bearer {_token()}"}
    t = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).json()
    assert "intent" not in t


def test_intent_survives_tier1(monkeypatch):
    import business.app as app_mod
    monkeypatch.setattr(app_mod.router_mod, "route",
                        lambda text, clf: {"label": "network", "source": "tier1", "margin": 0.1})
    H = {"Authorization": f"Bearer {_token()}"}
    t = client.post("/tasks", json={"kind": "echo", "payload": "x", "text": "dns не работает"}, headers=H).json()
    assert t["intent"] == "network" and t["intent_source"] == "tier1"
