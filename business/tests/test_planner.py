from __future__ import annotations

import datetime as dt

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


def _node(name, cores=4, env=None, age_sec=0, artifacts=None):
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id=f"node:{name}", cores=cores, env=env, artifacts=artifacts)
    client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)})
    if age_sec:
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=age_sec))
        with nodes._lock:  # noqa: SLF001
            nodes._state["nodes"][f"node:{name}"]["last_seen"] = old.replace(microsecond=0).isoformat()
            nodes._save()
    return f"node:{name}"


def test_choose_prefers_cores():
    _node("small", cores=2, env=["oci"])
    _node("big", cores=8, env=["oci"])
    picked = nodes.choose("oci")
    assert picked["node_id"] == "node:big"


def test_choose_filters_env():
    _node("wasm-only", cores=8, env=["wasm"])
    _node("oci-node", cores=2, env=["oci"])
    assert nodes.choose("oci")["node_id"] == "node:oci-node"
    assert nodes.choose("wasm")["node_id"] == "node:wasm-only"


def test_choose_skips_stale():
    _node("fresh", cores=2, env=["oci"])
    _node("stale", cores=16, env=["oci"], age_sec=600)
    assert nodes.choose("oci")["node_id"] == "node:fresh"


def test_plan_endpoint_404():
    _node("wasm-only", env=["wasm"])
    r = client.post("/tasks/plan", json={"env": "oci"})
    assert r.status_code == 404 and r.json()["detail"] == "no_suitable_node"


def test_plan_endpoint_ok():
    _node("oci-node", cores=4, env=["oci"])
    r = client.post("/tasks/plan", json={"env": "oci"})
    assert r.status_code == 200 and r.json()["node_id"] == "node:oci-node"


def test_choose_requires_digest_on_node():
    _node("with-artifact", cores=2, env=["oci"], artifacts=["sha256:" + "a" * 64])
    _node("without-artifact", cores=16, env=["oci"])
    picked = nodes.choose("oci", digest="a" * 64)
    assert picked["node_id"] == "node:with-artifact"
    assert nodes.choose("oci", digest="b" * 64) is None


def test_plan_endpoint_with_digest():
    _node("with-artifact", cores=2, env=["oci"], artifacts=["c" * 64])
    r = client.post("/tasks/plan", json={"env": "oci", "digest": "c" * 64})
    assert r.status_code == 200 and r.json()["node_id"] == "node:with-artifact"
    r2 = client.post("/tasks/plan", json={"env": "oci", "digest": "d" * 64})
    assert r2.status_code == 404
