from __future__ import annotations

from fastapi.testclient import TestClient

from business.app import app
from gnu import keys, manifest, nodes

client = TestClient(app)


def setup_function(_):
    nodes.reset()


def _mk_node(name="pc-1"):
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id=f"node:{name}")
    return m, keys.public_b64(pub)


def test_register_list_and_heartbeat():
    m, pub = _mk_node("pc-1")
    r = client.post("/nodes/register", json={"manifest": m, "pub": pub})
    assert r.status_code == 200 and r.json()["node_id"] == "node:pc-1"

    r = client.post("/nodes/heartbeat", json={"node_id": "node:pc-1"})
    assert r.status_code == 200

    r = client.get("/nodes")
    ids = [n["node_id"] for n in r.json()["nodes"]]
    assert "node:pc-1" in ids


def test_bad_manifest_rejected():
    m, _ = _mk_node("pc-x")
    _, other_pub = _mk_node("other")
    r = client.post("/nodes/register", json={"manifest": m, "pub": other_pub})
    assert r.status_code == 400


def _token(level="owner", subject="tester"):
    r = client.post("/auth", json={"idp": "web-key", "subject": subject, "ttl_s": 600, "level": level})
    return r.json()["token"]


def test_auth_levels():
    t = _token("guest")
    assert client.post("/tasks", json={"kind": "echo", "payload": "x"},
                       headers={"Authorization": f"Bearer {t}"}).status_code == 401
    t = _token("owner")
    assert client.post("/tasks", json={"kind": "echo", "payload": "x"},
                       headers={"Authorization": f"Bearer {t}"}).status_code == 200


def test_task_queue_claim_result():
    m, pub = _mk_node("pc-2")
    client.post("/nodes/register", json={"manifest": m, "pub": pub})
    H = {"Authorization": f"Bearer {_token(subject='owner-1')}"}

    t = client.post("/tasks", json={"kind": "echo", "payload": "hello"},
                    headers=H).json()
    assert t["status"] == "queued"
    assert t["subject"] == "owner-1" and t["auth_level"] == "owner"

    claimed = client.post("/tasks/claim", json={"node_id": "node:pc-2"},
                          headers=H).json()["task"]
    assert claimed and claimed["id"] == t["id"]

    r = client.post("/tasks/result", json={"task_id": t["id"], "node_id": "node:pc-2",
                                           "ok": True, "output": "hello"}, headers=H)
    assert r.status_code == 200

    tasks = client.get("/tasks").json()["tasks"]
    assert any(x["id"] == t["id"] and x["status"] == "done" for x in tasks)


def test_result_metrics_from_agent():
    m, pub = _mk_node("pc-m")
    client.post("/nodes/register", json={"manifest": m, "pub": pub})
    H = {"Authorization": f"Bearer {_token()}"}
    t = client.post("/tasks", json={"kind": "echo", "payload": "m"}, headers=H).json()
    client.post("/tasks/claim", json={"node_id": "node:pc-m"}, headers=H)
    r = client.post("/tasks/result", json={"task_id": t["id"], "node_id": "node:pc-m",
                                           "ok": True, "output": "ok",
                                           "metrics": {"elapsed_ms": 12, "mode": "local"}},
                    headers=H)
    assert r.status_code == 200
    saved = [x for x in client.get("/tasks").json()["tasks"] if x["id"] == t["id"]][0]
    assert saved["metrics"]["elapsed_ms"] == 12 and saved["metrics"]["mode"] == "local"


def test_claim_requires_auth_and_known_node():
    m, pub = _mk_node("pc-3")
    client.post("/nodes/register", json={"manifest": m, "pub": pub})
    H = {"Authorization": f"Bearer {_token()}"}

    client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H)

    assert client.post("/tasks/claim", json={"node_id": "node:pc-3"}).status_code == 401
    guest = {"Authorization": f"Bearer {_token('guest')}"}
    assert client.post("/tasks/claim", json={"node_id": "node:pc-3"}, headers=guest).status_code == 401
    assert client.post("/tasks/claim", json={"node_id": "node:nope"}, headers=H).status_code == 404


def test_target_node_and_result_binding():
    m1, pub1 = _mk_node("pc-4")
    m2, pub2 = _mk_node("pc-5")
    client.post("/nodes/register", json={"manifest": m1, "pub": pub1})
    client.post("/nodes/register", json={"manifest": m2, "pub": pub2})
    H = {"Authorization": f"Bearer {_token()}"}

    t = client.post("/tasks", json={"kind": "echo", "payload": "pinned",
                                    "target_node": "node:pc-5"}, headers=H).json()

    # результат по невзятой задаче отклоняется
    assert client.post("/tasks/result", json={"task_id": t["id"], "node_id": "node:pc-4",
                                              "ok": True, "output": "x"}, headers=H).status_code == 409

    # чужой узел задачу не видит
    assert client.post("/tasks/claim", json={"node_id": "node:pc-4"}, headers=H).json()["task"] is None
    assert client.post("/tasks/claim", json={"node_id": "node:pc-5"}, headers=H).json()["task"]["id"] == t["id"]

    # результат от другого узла отклоняется
    r = client.post("/tasks/result", json={"task_id": t["id"], "node_id": "node:pc-4",
                                           "ok": True, "output": "stolen"}, headers=H)
    assert r.status_code == 403

    # результат от того, кто взял, принимается
    assert client.post("/tasks/result", json={"task_id": t["id"], "node_id": "node:pc-5",
                                              "ok": True, "output": "ok"}, headers=H).status_code == 200
