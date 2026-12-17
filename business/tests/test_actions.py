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


def _tok(level="owner"):
    return client.post("/auth", json={"idp": "web-key", "subject": "tester", "ttl_s": 600, "level": level}).json()["token"]


def test_run_echo_ok():
    r = client.post("/actions/run", json={"action": "echo", "payload": {"text": "hi"}},
                    headers={"Authorization": f"Bearer {_tok()}"})
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True and body["action"] == "echo" and body["result"] == "hi"
    assert "deed" in body


def test_run_requires_auth():
    r = client.post("/actions/run", json={"action": "echo", "payload": {"text": "hi"}})
    assert r.status_code == 401


def test_run_summarize():
    text = ("Первый абзац про контроль и гарантии. " * 3 + "Второй тезис: узлы принадлежат владельцу. " * 3)
    r = client.post("/actions/run", json={"action": "summarize", "payload": {"text": text, "max_sentences": 1}},
                    headers={"Authorization": f"Bearer {_tok()}"})
    assert r.status_code == 200 and r.json()["ok"] and r.json()["result"]


def test_run_denied_and_unknown():
    r = client.post("/actions/run", json={"action": "nope", "payload": {}},
                    headers={"Authorization": f"Bearer {_tok()}"})
    assert r.json()["code"] == "unknown_action"
    r = client.post("/actions/run", json={"action": "delete_artifact", "payload": {"digest": "ab" * 32}},
                    headers={"Authorization": f"Bearer {_tok()}"})
    assert r.json()["code"] == "denied" and r.json()["required"] == "A3"


def test_run_docs_build():
    spec = {"title": "Демо-документ", "sections": [{"heading": "1. Раздел", "paragraphs": ["Текст."]}]}
    r = client.post("/actions/run", json={"action": "docs.build", "payload": spec},
                    headers={"Authorization": f"Bearer {_tok()}"})
    body = r.json()
    assert body["ok"] is True and body["action"] == "docs.build"
    assert body["result"]["bytes"] > 100 and len(body["result"]["sha256"]) == 64


def test_run_returns_verified_deed():
    import json
    from business.app import NODE_PUB
    from gnu import deed as deed_mod
    r = client.post("/actions/run", json={"action": "echo", "payload": {"text": "hi"}},
                    headers={"Authorization": f"Bearer {_tok()}"})
    body = r.json()
    assert "deed" in body and body["deed"]["v"] == 1
    cap = {"subject": "tester", "level": "owner", "action": "echo"}
    inp = json.dumps({"text": "hi"}, sort_keys=True, ensure_ascii=False)
    v = deed_mod.verify(body["deed"], NODE_PUB, capability=cap, input_text=inp, output_text="hi")
    assert v["ok"] is True
    v_bad = deed_mod.verify(body["deed"], NODE_PUB, capability=cap, input_text=inp, output_text="tampered")
    assert v_bad["ok"] is False and v_bad["reason"] == "output_mismatch"
