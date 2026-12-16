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


def _module(mid="lora-school-ru", lic="Apache-2.0", mtype="lora"):
    return {"id": mid, "type": mtype, "base_model": "qwen3-0.6b-mnn",
            "sha256": "a" * 64, "license": lic, "size": 11_000_000}


def test_register_and_list():
    r = client.post("/modules", json={"module": _module()},
                    headers={"Authorization": f"Bearer {_tok()}"})
    assert r.status_code == 200 and r.json()["id"] == "lora-school-ru"
    rows = client.get("/modules").json()["modules"]
    assert len(rows) == 1 and rows[0]["license"] == "Apache-2.0"


def test_license_denied():
    r = client.post("/modules", json={"module": _module(lic="CC-BY-NC-4.0")},
                    headers={"Authorization": f"Bearer {_tok()}"})
    assert r.status_code == 409 and r.json()["detail"] == "license_denied"


def test_missing_field():
    m = _module()
    del m["sha256"]
    r = client.post("/modules", json={"module": m},
                    headers={"Authorization": f"Bearer {_tok()}"})
    assert r.status_code == 400 and r.json()["detail"] == "bad_module"


def test_filter_by_type():
    H = {"Authorization": f"Bearer {_tok()}"}
    client.post("/modules", json={"module": _module("a", mtype="lora")}, headers=H)
    client.post("/modules", json={"module": _module("b", mtype="memory")}, headers=H)
    assert len(client.get("/modules?type=lora").json()["modules"]) == 1


def test_status_and_missing():
    H = {"Authorization": f"Bearer {_tok()}"}
    client.post("/modules", json={"module": _module()}, headers=H)
    r = client.post("/modules/lora-school-ru/status?status=installed", headers=H)
    assert r.status_code == 200 and r.json()["status"] == "installed"
    assert client.post("/modules/nope/status?status=disabled", headers=H).status_code == 404


def test_register_requires_auth():
    assert client.post("/modules", json={"module": _module()}).status_code == 401
