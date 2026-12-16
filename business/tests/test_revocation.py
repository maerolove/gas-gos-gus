from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import keys, nodes, status, status_store

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(status_store, "ROOT", tmp_path / "data")
    nodes.reset()
    yield


def _token(subject="tester"):
    return client.post("/auth", json={"idp": "web-key", "subject": subject,
                                      "ttl_s": 600, "level": "owner"}).json()["token"]


def _publish(revoked, seq=1, age_sec=0):
    import business.app as app_mod
    issued = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=age_sec)
    st = status.build(app_mod._PRIV if hasattr(app_mod, "_PRIV") else _priv(), seq=seq,
                      revoked=revoked, issued_at=issued)
    return client.post("/status/publish", json={"status": st},
                       headers={"Authorization": f"Bearer {_token('publisher')}"})


def _priv():
    import business.app as app_mod
    return app_mod.NODE_PRIV


def test_revoked_user_cannot_create_task():
    assert _publish(["tester"]).status_code == 200
    H = {"Authorization": f"Bearer {_token('tester')}"}
    r = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H)
    assert r.status_code == 403 and r.json()["detail"] == "revoked"


def test_no_list_allowed_by_default():
    H = {"Authorization": f"Bearer {_token('tester')}"}
    assert client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).status_code == 200


def test_required_policy_blocks_without_list(monkeypatch):
    monkeypatch.setenv("GAS_REQUIRE_STATUS", "1")
    H = {"Authorization": f"Bearer {_token('tester')}"}
    r = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H)
    assert r.status_code == 403 and r.json()["detail"] == "no_status_list"


def test_required_policy_allows_with_fresh_list(monkeypatch):
    monkeypatch.setenv("GAS_REQUIRE_STATUS", "1")
    assert _publish([]).status_code == 200
    H = {"Authorization": f"Bearer {_token('tester')}"}
    assert client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).status_code == 200


def test_other_user_allowed():
    assert _publish(["someone-else"]).status_code == 200
    H = {"Authorization": f"Bearer {_token('tester')}"}
    assert client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).status_code == 200


def test_stale_status_blocks():
    import json
    # публикация устаревшего списка запрещена — пишем файл напрямую, как «старый» список
    old = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=100 * 3600)
    st = status.build(_priv(), seq=1, revoked=[], issued_at=old)
    p = status_store.ROOT / "status.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st), encoding="utf-8")

    H = {"Authorization": f"Bearer {_token('tester')}"}
    r = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H)
    assert r.status_code == 403 and r.json()["detail"] == "stale_status_list"


def test_status_current_after_publish():
    assert client.get("/status/current").status_code == 404
    assert _publish(["tester"]).status_code == 200
    r = client.get("/status/current")
    assert r.status_code == 200 and "tester" in r.json()["revoked"]


def test_status_publish_requires_auth():
    st = status.build(_priv(), seq=1, revoked=[])
    assert client.post("/status/publish", json={"status": st}).status_code == 401
