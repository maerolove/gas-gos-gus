"""Приёмочные тесты GOS-core v0.1: реестр типизированных действий."""
from __future__ import annotations

from fastapi.testclient import TestClient

from business.app import app
from gnu import actions

client = TestClient(app)


def test_registry_lists_actions():
    r = client.get("/actions")
    assert r.status_code == 200
    ids = {a["id"] for a in r.json()["actions"]}
    assert {"echo", "summarize", "docs.build", "delete_artifact"} <= ids


def test_unknown_action_refused():
    r = client.post("/actions/validate", json={"action": "nope", "payload": {}, "level": 4})
    assert r.status_code == 200 and r.json() ["ok"] is False
    assert r.json()["code"] == "unknown_action"


def test_missing_slot_no_execution():
    r = client.post("/actions/validate", json={"action": "summarize", "payload": {}, "level": 2})
    body = r.json()
    assert body["ok"] is False and body["code"] == "missing_slot"
    assert body["missing"] == ["text"]


def test_level_denied():
    r = client.post("/actions/validate", json={"action": "delete_artifact", "payload": {"digest": "ab" * 32}, "level": 0})
    body = r.json()
    assert body["ok"] is False and body["code"] == "denied" and body["required"] == "A3"


def test_dry_run_requires_confirmation():
    payload = {"action": "delete_artifact", "payload": {"digest": "ab" * 32}, "level": 3}
    r = client.post("/actions/validate", json=payload)
    assert r.json() == {"ok": True, "dry_run": True, "code": "needs_confirmation", "action": "delete_artifact"}
    r2 = client.post("/actions/validate", json={**payload, "confirmed": True})
    assert r2.json()["ok"] is True and r2.json()["dry_run"] is False


def test_bad_type():
    r = client.post("/actions/validate", json={"action": "summarize", "payload": {"text": 123}, "level": 2})
    body = r.json()
    assert body["ok"] is False and body["code"] == "bad_type" and body["field"] == "text"


def test_ok_validate():
    r = client.post("/actions/validate", json={"action": "echo", "payload": {"text": "hi"}, "level": 0})
    assert r.json() == {"ok": True, "dry_run": False, "action": "echo"}
    assert actions.get("echo")["runner"] == "local"
