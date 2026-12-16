from __future__ import annotations

from fastapi.testclient import TestClient

from business.app import app

client = TestClient(app)


def test_webapp_served():
    r = client.get("/webapp")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "GAS" in r.text and "/surface/state" in r.text


def test_webapp_has_token_param_handling():
    r = client.get("/webapp?t=abc&node=node:x")
    assert r.status_code == 200
    assert "URLSearchParams" in r.text and "gas_token" in r.text
