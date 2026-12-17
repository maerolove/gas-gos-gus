from __future__ import annotations

import base64
import hashlib
import json
import sys

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import artifacts, nodes, runner

client = TestClient(app)


@pytest.fixture(autouse=True)
def tmp_root(tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "ROOT", tmp_path / "artifacts")
    # не трогаем живой data/nodes.json при прогоне тестов
    monkeypatch.setattr(nodes, "FILE", tmp_path / "nodes.json")
    nodes.reset()
    return tmp_path


def _manifest(blob: bytes, license="Apache-2.0", entry=None):
    digest = hashlib.sha256(blob).hexdigest()
    return {
        "v": 1, "id": "gas/echo:0.1.0", "kind": "oci",
        "digest": f"sha256:{digest}", "size": len(blob),
        "entrypoint": entry or [sys.executable, "-c", "print('hello')"],
        "env": ["oci"], "arch": ["x86_64"], "network": "none",
        "license": license, "stage": "стенд",
    }, digest


def _allow_local(monkeypatch):
    """Явный opt-in локального тестового профиля runner (T1: только local-unsafe + ENV=1)."""
    monkeypatch.setenv(runner.LOCAL_ENV, "1")


def test_save_and_get():
    blob = b"echo-binary"
    man, digest = _manifest(blob)
    saved = artifacts.save(man, blob)
    assert saved["digest"].endswith(digest)
    assert artifacts.get(digest)["id"] == man["id"]
    assert artifacts.blob_path(digest).read_bytes() == blob


def test_bad_digest():
    blob = b"data"
    man, _ = _manifest(blob)
    man["digest"] = "sha256:" + "0" * 64
    with pytest.raises(artifacts.ArtifactError) as e:
        artifacts.save(man, blob)
    assert e.value.code == "artifact_digest_mismatch"


def test_license_denied():
    blob = b"data"
    man, _ = _manifest(blob, license="CC-BY-NC-4.0")
    with pytest.raises(artifacts.ArtifactError) as e:
        artifacts.save(man, blob, contour="pilot")
    assert e.value.code == "license_denied"


def test_run_ok(monkeypatch):
    blob = b"x"
    man, digest = _manifest(blob, entry=[sys.executable, "-c", "print('hello')"])
    artifacts.save(man, blob)
    _allow_local(monkeypatch)
    res = runner.run(digest, mode="local-unsafe")
    assert res["ok"] and res["exit_code"] == 0 and res["digest"] == digest
    assert res["mode"] == "local-unsafe"


def test_artifact_missing(monkeypatch):
    _allow_local(monkeypatch)
    res = runner.run("f" * 64, mode="local-unsafe")
    assert res == {"ok": False, "code": "artifact_missing"}


def test_tampered_blob(monkeypatch):
    blob = b"good"
    man, digest = _manifest(blob)
    artifacts.save(man, blob)
    artifacts.blob_path(digest).write_bytes(b"evil")
    _allow_local(monkeypatch)
    res = runner.run(digest, mode="local-unsafe")
    assert res["code"] == "artifact_digest_mismatch"


def test_network_denied(monkeypatch):
    _allow_local(monkeypatch)
    res = runner.run("f" * 64, network="bridge", allow_bridge=False, mode="local-unsafe")
    assert res["code"] == "network_denied"


def test_timeout(monkeypatch):
    blob = b"x"
    man, digest = _manifest(blob, entry=[sys.executable, "-c", "import time; time.sleep(5)"])
    artifacts.save(man, blob)
    _allow_local(monkeypatch)
    res = runner.run(digest, limits={"ms": 300}, mode="local-unsafe")
    assert res["code"] == "timeout" and res["ok"] is False
    assert res["mode"] == "local-unsafe"


def _token(level="owner", subject="tester"):
    r = client.post("/auth", json={"idp": "web-key", "subject": subject, "ttl_s": 600, "level": level})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _mk_node(name):
    from gnu import keys, manifest as man_mod
    priv, pub = keys.new_keypair()
    m = man_mod.build(priv, node_id=f"node:{name}")
    client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)})
    return f"node:{name}"


def test_task_container_runs(monkeypatch):
    nodes.reset()
    node_id = _mk_node("pc-9")
    blob = b"x"
    man, digest = _manifest(blob, entry=[sys.executable, "-c", "print('task-ok')"])
    artifacts.save(man, blob)

    # локальный тестовый профиль tasks_run (до T4): только явный ENV=1
    monkeypatch.setenv(runner.LOCAL_ENV, "1")
    H = {"Authorization": f"Bearer {_token()}"}
    task = client.post("/tasks", json={
        "kind": "container",
        "payload": json.dumps({"digest": digest, "limits": {"ms": 5000}}),
        "target_node": node_id,
    }, headers=H).json()

    resp = client.post("/tasks/run", json={"node_id": node_id}, headers=H)
    assert resp.status_code == 200, resp.text
    got = resp.json()
    assert got["result"]["ok"] and got["result"]["exit_code"] == 0
    assert got["result"]["mode"] == "local-unsafe"

    done = [t for t in client.get("/tasks").json()["tasks"] if t["id"] == task["id"]][0]
    assert done["status"] == "done"
    assert done["metrics"]["elapsed_ms"] >= 0
    assert done["metrics"]["digest"] == digest
    assert done["metrics"]["mode"] == "local-unsafe"


def test_task_container_missing_artifact():
    nodes.reset()
    node_id = _mk_node("pc-10")
    H = {"Authorization": f"Bearer {_token()}"}
    task = client.post("/tasks", json={
        "kind": "container",
        "payload": json.dumps({"digest": "e" * 64}),
        "target_node": node_id,
    }, headers=H).json()

    got = client.post("/tasks/run", json={"node_id": node_id}, headers=H).json()
    assert got["result"]["code"] == "artifact_missing"
    done = [t for t in client.get("/tasks").json()["tasks"] if t["id"] == task["id"]][0]
    assert done["status"] == "failed"


def _signed_manifest(blob: bytes):
    from gnu import keys
    from gnu.canon import canon
    priv, pub = keys.new_keypair()
    man, digest = _manifest(blob)
    man["author"] = keys.public_b64(pub)
    body = {k: v for k, v in man.items() if k != "author_sig"}
    man["author_sig"] = keys.sign(priv, canon(body))
    return man, digest


def test_blob_endpoint():
    blob = b"blob-bytes"
    man, digest = _manifest(blob)
    artifacts.save(man, blob)
    r = client.get(f"/artifacts/{digest}/blob")
    assert r.status_code == 200 and r.content == blob
    assert client.get("/artifacts/" + "f" * 64 + "/blob").status_code == 404


def test_api_artifact_requires_auth():
    blob = b"x"
    man, _ = _manifest(blob)
    r = client.post("/artifacts", json={"manifest": man, "blob_b64": base64.b64encode(blob).decode()})
    assert r.status_code == 401


def test_api_artifact_requires_signature():
    blob = b"unsigned"
    man, _ = _manifest(blob)
    H = {"Authorization": f"Bearer {_token()}"}
    r = client.post("/artifacts", json={"manifest": man, "blob_b64": base64.b64encode(blob).decode()}, headers=H)
    assert r.status_code == 400 and r.json()["detail"] == "artifact_unsigned"


def test_api_artifact_accepts_signed():
    blob = b"signed-data"
    man, _ = _signed_manifest(blob)
    H = {"Authorization": f"Bearer {_token()}"}
    r = client.post("/artifacts", json={"manifest": man, "blob_b64": base64.b64encode(blob).decode()}, headers=H)
    assert r.status_code == 200 and r.json()["id"] == man["id"]


def test_push_remote_ok(monkeypatch):
    blob = b"push-me"
    man, digest = _manifest(blob)
    artifacts.save(man, blob)

    import io
    import urllib.request

    class Resp(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    calls = {}

    def fake_urlopen(req, timeout=0):
        calls["url"] = req.full_url
        calls["auth"] = req.get_header("Authorization")
        return Resp(b'{"id": "gas/echo:0.1.0"}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    res = artifacts.push_remote(digest, "http://10.0.0.5:8100", "tok")
    assert res["ok"] and res["status"] == 200
    assert calls["url"].endswith("/artifacts") and calls["auth"] == "Bearer tok"


def test_push_remote_missing():
    with pytest.raises(artifacts.ArtifactError) as e:
        artifacts.push_remote("a" * 64, "http://127.0.0.1:1", "tok")
    assert e.value.code == "artifact_missing"
