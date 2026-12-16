from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import modules

client = TestClient(app)


@pytest.fixture(autouse=True)
def tmp_registry(tmp_path, monkeypatch):
    monkeypatch.setattr(modules, "ROOT", tmp_path / "modules")
    yield


def _tok():
    return client.post("/auth", json={"idp": "web-key", "subject": "tester",
                                      "ttl_s": 600, "level": "owner"}).json()["token"]


def _add(mid, mtype="lora", intents=None, status="available", priority=0, base="qwen3-0.6b-mnn"):
    return client.post("/modules", json={"module": {
        "id": mid, "type": mtype, "base_model": base, "sha256": "a" * 64,
        "license": "Apache-2.0", "size": 10_000_000, "status": status,
        "intents": intents or [], "priority": priority,
    }}, headers={"Authorization": f"Bearer {_tok()}"})


def test_route_code_picks_code_modules():
    _add("lora-code", intents=["code"], status="installed", priority=1)
    _add("lora-lang", mtype="lang", intents=["lang"], status="installed")
    _add("lora-system", intents=["system"], status="available")

    res = client.post("/weights/route", json={"intent": "code"}).json()
    assert res["intent"] == "code"
    assert res["chain"][0] == "lora-code"
    assert "lora-system" not in res["chain"]
    assert res["base"] == "qwen3-0.6b-mnn"


def test_route_devops_uses_two_tags():
    _add("lora-code", intents=["code"])
    _add("lora-system", intents=["system"], status="installed")
    res = client.post("/weights/route", json={"intent": "devops"}).json()
    assert set(res["chain"]) == {"lora-code", "lora-system"}
    assert res["chain"][0] == "lora-system"  # installed выше


def test_route_respects_base_model():
    _add("lora-a", intents=["code"], base="qwen3-0.6b-mnn")
    _add("lora-b", intents=["code"], base="qwen2.5-1.5b")
    res = client.post("/weights/route", json={"intent": "code", "base_model": "qwen2.5-1.5b"}).json()
    assert res["chain"] == ["lora-b"] and res["base"] == "qwen2.5-1.5b"


def test_route_disabled_excluded_and_empty():
    _add("lora-x", intents=["code"], status="disabled")
    res = client.post("/weights/route", json={"intent": "code"}).json()
    assert res["chain"] == [] and res["reason"] == "no matching modules"
