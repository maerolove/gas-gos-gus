from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import artifacts, modules, nodes

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "ROOT", tmp_path / "art")
    monkeypatch.setattr(modules, "ROOT", tmp_path / "mod")
    nodes.reset()
    yield


def test_bootstrap_shape():
    r = client.get("/bootstrap")
    assert r.status_code == 200
    d = r.json()
    assert d["spec_version"] == "1.0"
    assert d["core"]["max_bytes"] == 1572864
    assert {g["id"] for g in d["guarantees"]} == {"classify", "docx", "state"}
    assert d["planes"] == {"personal": "local-first", "global": "opt-in"}
    assert d["links"]["bits"] == "/surface/bits"


def test_bootstrap_counts_catalogs():
    import base64
    import hashlib

    from gnu import keys
    from gnu.canon import canon

    blob = b"x"
    digest = hashlib.sha256(blob).hexdigest()
    priv, pub = keys.new_keypair()
    man = {"v": 1, "id": "a:1", "kind": "oci", "digest": "sha256:" + digest,
           "size": 1, "entrypoint": ["/bin/echo"], "env": ["oci"],
           "arch": ["x86_64"], "network": "none", "license": "Apache-2.0",
           "stage": "стенд", "author": keys.public_b64(pub)}
    man["author_sig"] = keys.sign(priv, canon({k: v for k, v in man.items() if k != "author_sig"}))
    tok = client.post("/auth", json={"idp": "web-key", "subject": "t", "ttl_s": 600,
                                     "level": "owner"}).json()["token"]
    client.post("/artifacts", json={"manifest": man, "blob_b64": base64.b64encode(blob).decode()},
                headers={"Authorization": f"Bearer {tok}"})
    client.post("/modules", json={"module": {"id": "m1", "type": "lora", "sha256": "a" * 64,
                                             "license": "Apache-2.0", "size": 10}},
                headers={"Authorization": f"Bearer {tok}"})
    d = client.get("/bootstrap").json()
    assert d["catalogs"]["artifacts"] == 1 and d["catalogs"]["modules"] == 1
