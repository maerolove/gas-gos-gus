from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import nodes
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean():
    nodes.reset()
    yield
    nodes.reset()


def _tok():
    return client.post("/auth", json={"idp": "web-key", "subject": "tester",
                                      "ttl_s": 600, "level": "owner"}).json()["token"]


def _mk_tasks(n=2):
    H = {"Authorization": f"Bearer {_tok()}"}
    ids = []
    for _ in range(n):
        t = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).json()
        ids.append(t["id"])
    return ids


def test_surface_text():
    ids = _mk_tasks(2)
    r = client.get("/surface/text")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert ids[0][:8] in r.text and "STATUS" in r.text


def test_surface_html():
    _mk_tasks(1)
    r = client.get("/surface/html")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "<table" in r.text and "GAS · задачи" in r.text


def test_surface_bits():
    ids = _mk_tasks(3)
    r = client.get("/surface/bits")
    assert r.status_code == 200 and r.text == "000"
    assert len(r.text) == len(ids)


def test_surface_state_requires_auth():
    r = client.get("/surface/state")
    assert r.status_code == 401


def test_surface_state_filters_tasks():
    H = {"Authorization": f"Bearer {_tok()}"}
    t1 = client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H).json()
    H2 = {"Authorization": "Bearer " + client.post(
        "/auth", json={"idp": "web-key", "subject": "other", "ttl_s": 600,
                       "level": "owner"}).json()["token"]}
    t2 = client.post("/tasks", json={"kind": "echo", "payload": "y"}, headers=H2).json()

    r = client.get("/surface/state", headers=H).json()
    ids = [x["task_id"] for x in r["tasks"]]
    assert t1["id"] in ids and t2["id"] not in ids
    assert r["schema_version"] == "1.0" and r["snapshot_id"]
    assert r["viewer"]["subject_id"] == "tester" and r["viewer"]["level"] == "owner"
    assert r["stale_after_s"] == 30 and "data_as_of" in r
    assert r["tasks"][0]["is_mine"] is True


def test_surface_state_admin_sees_all():
    H = {"Authorization": f"Bearer {_tok()}"}
    client.post("/tasks", json={"kind": "echo", "payload": "x"}, headers=H)
    H3 = {"Authorization": "Bearer " + client.post(
        "/auth", json={"idp": "web-key", "subject": "boss", "ttl_s": 600,
                       "level": "org"}).json()["token"]}
    r = client.get("/surface/state", headers=H3).json()
    assert len(r["tasks"]) >= 1


def test_surface_state_shows_own_node():
    from gnu import keys, manifest
    tok = client.post("/auth", json={"idp": "web-key", "subject": "alice", "ttl_s": 600,
                                     "level": "owner"}).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id="node:alice-pc")
    client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)}, headers=H)
    r = client.get("/surface/state", headers=H).json()
    assert any(n["node_id"] == "node:alice-pc" for n in r["nodes"])


def test_surface_state_marks_stale_node():
    import datetime as dt
    from gnu import keys, manifest
    tok = client.post("/auth", json={"idp": "web-key", "subject": "bob", "ttl_s": 600,
                                     "level": "owner"}).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id="node:bob-old")
    client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)}, headers=H)
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=120)).replace(microsecond=0)
    with nodes._lock:  # noqa: SLF001
        nodes._state["nodes"]["node:bob-old"]["last_seen"] = old.isoformat()
        nodes._save()
    r = client.get("/surface/state", headers=H).json()
    row = [n for n in r["nodes"] if n["node_id"] == "node:bob-old"][0]
    assert row["stale"] is True


def test_surface_unknown():
    assert client.get("/surface/8k").status_code == 400
