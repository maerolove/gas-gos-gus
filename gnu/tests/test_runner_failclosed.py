"""T1: fail-closed политика runner и общий guard /run и /tasks/run.

Негативные сценарии: без docker/флага payload не исполняется на хосте
(проверяется spy на subprocess.run), mode=local запрещён, bridge без разрешения
запрещён, HTTP-маршруты требуют A2, /auth по умолчанию выключен.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import artifacts, keys, manifest as manifest_mod, nodes, runner, status, status_store

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    # Живые data/ не изменяются: артефакты, узлы и статус-лист — во временном каталоге.
    monkeypatch.setattr(artifacts, "ROOT", tmp_path / "artifacts")
    monkeypatch.setattr(nodes, "FILE", tmp_path / "nodes.json")
    monkeypatch.setattr(status_store, "ROOT", tmp_path / "status")
    nodes.reset()
    yield


def _artifact(entry=None, blob: bytes = b"x"):
    digest = hashlib.sha256(blob).hexdigest()
    man = {
        "v": 1, "id": "gas/echo:0.1.0", "kind": "oci",
        "digest": f"sha256:{digest}", "size": len(blob),
        "entrypoint": entry or [sys.executable, "-c", "print('hello')"],
        "env": ["oci"], "arch": ["x86_64"], "network": "none",
        "license": "Apache-2.0", "stage": "стенд",
    }
    artifacts.save(man, blob)
    return man, digest


def _token(level: str = "owner", subject: str = "tester") -> str:
    r = client.post("/auth", json={"idp": "web-key", "subject": subject, "ttl_s": 600, "level": level})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _mk_node(name: str) -> str:
    priv, pub = keys.new_keypair()
    m = manifest_mod.build(priv, node_id=f"node:{name}")
    r = client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)})
    assert r.status_code == 200, r.text
    return f"node:{name}"


def _task(node_id: str, digest: str, token: str, extra: dict | None = None) -> dict:
    payload = {"digest": digest, "limits": {"ms": 5000}}
    payload.update(extra or {})
    r = client.post("/tasks", json={
        "kind": "container",
        "payload": json.dumps(payload),
        "target_node": node_id,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    return r.json()


def test_t1_no_cli(monkeypatch):
    # docker CLI отсутствует, GAS_RUNNER_ALLOW_LOCAL снят (conftest)
    monkeypatch.setattr(runner.shutil, "which", lambda name: None)
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        raise AssertionError(f"полезная нагрузка не должна запускаться: {cmd}")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    _, digest = _artifact([sys.executable, "-c", "print('must-not-run')"])

    for mode in ("auto", "docker"):
        assert runner.run(digest, mode=mode) == {"ok": False, "code": "sandbox_unavailable"}
    assert calls == []

    # HTTP-задача без docker и без флага тоже не исполняется на хосте
    node_id = _mk_node("pc-no-cli")
    token = _token(subject="owner-no-cli")
    task = _task(node_id, digest, token)
    r = client.post("/tasks/run", json={"node_id": node_id}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 409 and r.json()["detail"] == "sandbox_unavailable"
    assert calls == []
    done = [t for t in client.get("/tasks").json()["tasks"] if t["id"] == task["id"]][0]
    assert done["status"] == "failed"
    assert json.loads(done["result"])["code"] == "sandbox_unavailable"


@pytest.mark.parametrize("stdout,rc", [
    (b"error during load\n", 1),
    (b"", 0),
    (b"Loaded image:   \n", 0),
])
def test_t1_load_failed(monkeypatch, stdout, rc):
    monkeypatch.setattr(runner.shutil, "which", lambda name: "/usr/bin/docker")
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, rc, stdout=stdout, stderr=b"")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    _, digest = _artifact()

    res = runner.run(digest, mode="auto")
    assert res == {"ok": False, "code": "sandbox_unavailable"}
    # запускался только docker load; docker run (payload) не запускался
    assert len(calls) == 1 and calls[0][:2] == ["docker", "load"]


def test_t1_load_oserror(monkeypatch):
    monkeypatch.setattr(runner.shutil, "which", lambda name: "/usr/bin/docker")
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        raise OSError("cannot exec docker")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    _, digest = _artifact()

    assert runner.run(digest, mode="auto") == {"ok": False, "code": "sandbox_unavailable"}
    assert len(calls) == 1 and calls[0][:2] == ["docker", "load"]


def test_t1_timeout(monkeypatch):
    real_run = subprocess.run
    real_which = runner.shutil.which

    # (1) таймаут загрузки образа: payload не запускается
    monkeypatch.setattr(runner.shutil, "which", lambda name: "/usr/bin/docker")
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        raise subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    _, digest = _artifact()
    assert runner.run(digest, mode="auto") == {"ok": False, "code": "timeout"}
    assert len(calls) == 1 and calls[0][:2] == ["docker", "load"]

    # (2) таймаут исполнения: только явный local-unsafe + ENV=1
    monkeypatch.setattr(runner.subprocess, "run", real_run)
    monkeypatch.setattr(runner.shutil, "which", real_which)
    monkeypatch.setenv("GAS_RUNNER_ALLOW_LOCAL", "1")
    _, digest_sleep = _artifact([sys.executable, "-c", "import time; time.sleep(5)"])
    res = runner.run(digest_sleep, limits={"ms": 300}, mode="local-unsafe")
    assert res["code"] == "timeout" and res["ok"] is False
    assert res["mode"] == "local-unsafe"


def test_t1_explicit_local_only(monkeypatch):
    real_run = subprocess.run
    _, digest = _artifact([sys.executable, "-c", "print('local-ok')"])

    monkeypatch.delenv("GAS_RUNNER_ALLOW_LOCAL", raising=False)
    monkeypatch.setattr(runner.shutil, "which", lambda name: None)
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        raise AssertionError(f"payload must not run: {cmd}")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)

    # без флага запрещены и прежний local, и local-unsafe
    assert runner.run(digest, mode="local") == {"ok": False, "code": "mode_denied"}
    assert runner.run(digest, mode="local-unsafe") == {"ok": False, "code": "mode_denied"}
    assert calls == []

    # ENV=1 сам по себе не разрешает auto/docker откатываться в local
    monkeypatch.setenv("GAS_RUNNER_ALLOW_LOCAL", "1")
    assert runner.run(digest, mode="auto") == {"ok": False, "code": "sandbox_unavailable"}
    assert runner.run(digest, mode="local") == {"ok": False, "code": "mode_denied"}
    assert calls == []

    # явный opt-in: mode=local-unsafe + ENV=1 исполняет на хосте
    monkeypatch.setattr(runner.subprocess, "run", real_run)
    res = runner.run(digest, mode="local-unsafe")
    assert res["ok"] and res["exit_code"] == 0 and res["digest"] == digest
    assert res["mode"] == "local-unsafe"

    # HTTP /run всегда auto: даже при ENV=1 без docker — sandbox_unavailable
    http_calls = []

    def http_spy(cmd, *a, **kw):
        http_calls.append(list(cmd))
        raise AssertionError(f"payload must not run: {cmd}")

    monkeypatch.setattr(runner.shutil, "which", lambda name: None)
    monkeypatch.setattr(runner.subprocess, "run", http_spy)
    token = _token(subject="owner-http")
    r = client.post("/run", json={"digest": digest}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 409 and r.json()["detail"] == "sandbox_unavailable"
    assert http_calls == []


def test_t1_network_policy(monkeypatch):
    _, digest = _artifact([sys.executable, "-c", "print('net')"])
    monkeypatch.setenv("GAS_RUNNER_ALLOW_LOCAL", "1")
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        raise AssertionError(f"payload must not run: {cmd}")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)

    # runner: bridge без allow_bridge и любое значение, кроме none, запрещены
    assert runner.run(digest, network="bridge", allow_bridge=False, mode="local-unsafe") == {
        "ok": False, "code": "network_denied"}
    assert runner.run(digest, network="host", allow_bridge=False, mode="local-unsafe") == {
        "ok": False, "code": "network_denied"}
    assert calls == []

    # HTTP /run: сеть только none, allow_bridge не открывает bridge
    token = _token(subject="owner-net")
    H = {"Authorization": f"Bearer {token}"}
    for payload in (
        {"digest": digest, "network": "bridge"},
        {"digest": digest, "network": "bridge", "allow_bridge": True},
    ):
        r = client.post("/run", json=payload, headers=H)
        assert r.status_code == 403 and r.json()["detail"] == "network_denied"
    assert calls == []

    # /tasks/run: bridge в payload задачи даёт 403 network_denied, задача failed
    node_id = _mk_node("pc-net")
    task = _task(node_id, digest, token, extra={"network": "bridge"})
    r = client.post("/tasks/run", json={"node_id": node_id}, headers=H)
    assert r.status_code == 403 and r.json()["detail"] == "network_denied"
    assert calls == []
    done = [t for t in client.get("/tasks").json()["tasks"] if t["id"] == task["id"]][0]
    assert done["status"] == "failed"
    assert json.loads(done["result"])["code"] == "network_denied"


def test_t1_both_routes_auth():
    cases = [("/run", {"digest": "f" * 64}), ("/tasks/run", {"node_id": "node:any"})]

    for path, payload in cases:
        # без токена -> 401 unauthorized
        r = client.post(path, json=payload)
        assert r.status_code == 401 and r.json()["detail"] == "unauthorized"
        # невалидный токен -> 401 unauthorized
        r = client.post(path, json=payload, headers={"Authorization": "Bearer garbage"})
        assert r.status_code == 401 and r.json()["detail"] == "unauthorized"
        # A1 (device) недостаточен -> 403 denied
        a1 = _token(level="device", subject="device-1")
        r = client.post(path, json=payload, headers={"Authorization": f"Bearer {a1}"})
        assert r.status_code == 403 and r.json()["detail"] == "denied"

    # A2 (owner) проходит guard: /run упирается в отсутствующий артефакт, не в 401/403
    owner = _token(level="owner", subject="owner-1")
    H = {"Authorization": f"Bearer {owner}"}
    r = client.post("/run", json={"digest": "f" * 64}, headers=H)
    assert r.status_code == 409 and r.json()["detail"] == "artifact_missing"
    # /tasks/run с A2 проходит guard и доходит до проверки узла -> 404
    r = client.post("/tasks/run", json={"node_id": "node:absent"}, headers=H)
    assert r.status_code == 404

    # отозванный A2 получает 403 revoked на обоих маршрутах
    import business.app as app_mod
    st = status.build(app_mod.NODE_PRIV, seq=1, revoked=["revoked-user"])
    pub_res = status_store.publish(st, app_mod.NODE_PUB)
    assert pub_res.get("ok") is True
    revoked = _token(level="owner", subject="revoked-user")
    for path, payload in cases:
        r = client.post(path, json=payload, headers={"Authorization": f"Bearer {revoked}"})
        assert r.status_code == 403 and r.json()["detail"] == "revoked"


def test_t1_failed_task(monkeypatch):
    node_id = _mk_node("pc-fail")
    monkeypatch.setenv("GAS_RUNNER_ALLOW_LOCAL", "1")
    _, digest = _artifact([sys.executable, "-c", "raise SystemExit(3)"])
    token = _token(level="owner", subject="owner-fail")
    H = {"Authorization": f"Bearer {token}"}
    task = _task(node_id, digest, token)

    r = client.post("/tasks/run", json={"node_id": node_id}, headers=H)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["result"]["ok"] is False and got["result"]["exit_code"] == 3

    done = [t for t in client.get("/tasks").json()["tasks"] if t["id"] == task["id"]][0]
    assert done["status"] == "failed"
    assert json.loads(done["result"])["exit_code"] == 3
    assert done["metrics"]["mode"] == "local-unsafe"


def test_t1_issuer_off(monkeypatch):
    payload = {"idp": "web-key", "subject": "tester", "ttl_s": 600, "level": "owner"}
    monkeypatch.delenv("GAS_AUTH_ISSUE", raising=False)
    r = client.post("/auth", json=payload)
    assert r.status_code == 403 and r.json()["detail"] == "issuer_off"
    assert "token" not in r.json()

    # в тестовом профиле (GAS_AUTH_ISSUE=1) выдача работает
    monkeypatch.setenv("GAS_AUTH_ISSUE", "1")
    r2 = client.post("/auth", json=payload)
    assert r2.status_code == 200 and r2.json()["token"]
