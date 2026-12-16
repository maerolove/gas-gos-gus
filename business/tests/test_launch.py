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


def _node(name, display=None):
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id=f"node:{name}", display=display)
    client.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)})
    return f"node:{name}"


def test_launch_with_display():
    nid = _node("tv", {"surface": "webapp", "uri": "https://gas.example/s/tv",
                       "size_class": "gui", "title": "Телевизор"})
    r = client.get(f"/nodes/{nid}/launch")
    assert r.status_code == 200
    d = r.json()["display"]
    assert d["surface"] == "webapp" and d["uri"].endswith("/s/tv")
    assert d["size_class"] == "gui" and d["title"] == "Телевизор"
    assert d["node_id"] == nid


def test_launch_defaults():
    nid = _node("plain")
    d = client.get(f"/nodes/{nid}/launch").json()["display"]
    assert d["surface"] == "web" and d["uri"] == "/surface/state"
    assert d["auth"] == "required" and d["size_class"] == "text"


def test_launch_unknown():
    assert client.get("/nodes/node:nope/launch").status_code == 404


def test_bits_surface_is_valid_for_launch():
    nid = _node("pager", {"surface": "bits", "uri": "/surface/bits",
                          "auth": "none", "size_class": "bits"})
    d = client.get(f"/nodes/{nid}/launch").json()["display"]
    assert d["surface"] == "bits" and d["auth"] == "none"
