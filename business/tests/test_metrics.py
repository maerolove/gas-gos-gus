from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import keys, manifest, nodes

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean():
    nodes.reset()
    yield
    nodes.reset()


def _tok():
    return client.post("/auth", json={"idp": "web-key", "subject": "tester",
                                      "ttl_s": 600, "level": "owner"}).json()["token"]


def _node(name):
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id=f"node:{name}")
    client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)})
    return f"node:{name}"


def _task_with_metrics(node_id, ms, mode="local"):
    H = {"Authorization": f"Bearer {_tok()}"}
    t = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).json()
    client.post("/tasks/claim", json={"node_id": node_id}, headers=H)
    client.post("/tasks/result", json={"task_id": t["id"], "node_id": node_id, "ok": True,
                                       "output": "ok",
                                       "metrics": {"elapsed_ms": ms, "mode": mode}},
                headers=H)
    return t


def test_aggregate_by_node():
    a = _node("a")
    b = _node("b")
    _task_with_metrics(a, 100)
    _task_with_metrics(a, 300)
    _task_with_metrics(b, 50, mode="docker")

    res = client.get("/metrics/nodes").json()["nodes"]
    assert res[a]["tasks"] == 2 and res[a]["avg_ms"] == 200.0
    assert res[a]["min_ms"] == 100 and res[a]["max_ms"] == 300
    assert res[b]["tasks"] == 1 and res[b]["modes"] == {"docker": 1}


def test_aggregate_ignores_tasks_without_metrics():
    a = _node("c")
    H = {"Authorization": f"Bearer {_tok()}"}
    t = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).json()
    client.post("/tasks/claim", json={"node_id": a}, headers=H)
    client.post("/tasks/result", json={"task_id": t["id"], "node_id": a, "ok": True,
                                       "output": "ok"}, headers=H)
    assert client.get("/metrics/nodes").json()["nodes"] == {}
