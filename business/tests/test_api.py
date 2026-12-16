from __future__ import annotations

from fastapi.testclient import TestClient

from business.app import app
from gnu import capability, keys, manifest

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["trust"] == "self-asserted"


def test_summarize():
    text = ("Первый абзац про контроль и гарантии. " * 3 +
            "Второй тезис: узлы должны принадлежать владельцу. " * 3 +
            "Третий: проверять надо ресурсы, а не код. " * 3)
    r = client.post("/summarize", json={"text": text, "max_sentences": 2})
    assert r.status_code == 200
    assert r.json()["summary"]


def test_docs_docx():
    spec = {
        "title": "Протокол ЕТК (демо)",
        "subtitle": "Сформировано локально",
        "sections": [
            {"heading": "1. Средства", "table": {"headers": ["№", "Тип", "Модель"],
                                                   "rows": [[1, "ПК", "Demo"]]}},
            {"heading": "2. Вывод", "paragraphs": ["Замечаний нет."]},
        ],
    }
    r = client.post("/docs", json=spec)
    assert r.status_code == 200
    assert r.content[:2] == b"PK"


def test_manifest_roundtrip():
    r = client.get("/manifest")
    m = r.json()
    pub = client.get("/node_pub").json()["pub"]
    assert manifest.verify(m, keys.load_public(pub))


def test_deed_roundtrip():
    node_pub = keys.load_public(client.get("/node_pub").json()["pub"])
    m = client.get("/manifest").json()
    owner_priv, owner_pub = keys.new_keypair()
    cap = capability.issue(owner_priv, subject="ed25519:owner", audience=m["node_id"],
                           action="summarize", limits={"max_tokens": 128})
    assert capability.verify(cap, owner_pub, audience=m["node_id"])["ok"]

    r = client.post("/deed", json={"capability": cap, "input_text": "a", "output_text": "b"})
    assert r.status_code == 200
    d = r.json()
    v = client.post("/deed/verify", json={"deed": d, "capability": cap, "input_text": "a", "output_text": "b"})
    assert v.status_code == 200 and v.json()["ok"]


def test_deed_tamper_rejected():
    node_pub = keys.load_public(client.get("/node_pub").json()["pub"])
    m = client.get("/manifest").json()
    owner_priv, _ = keys.new_keypair()
    cap = capability.issue(owner_priv, subject="s", audience=m["node_id"], action="summarize")
    d = client.post("/deed", json={"capability": cap, "input_text": "a", "output_text": "b"}).json()
    v = client.post("/deed/verify", json={"deed": d, "capability": cap, "input_text": "a", "output_text": "X"})
    assert v.status_code == 400 and v.json()["reason"] == "output_mismatch"
