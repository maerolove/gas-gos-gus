from __future__ import annotations

from gnu import capability, deed, keys, manifest


def test_reflex_action_allowed():
    priv, pub = keys.new_keypair()
    cap = capability.issue(priv, subject="ed25519:owner", audience="node:A", action="reflex",
                           limits={"cpu_sec": 1})
    assert capability.verify(cap, pub, audience="node:A")["ok"]


def test_reflex_deed_metrics():
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id="node:A")
    cap = capability.issue(priv, subject="s", audience="node:A", action="reflex")
    d = deed.build(priv, capability=cap, input_text="disk 97%", output_text="action=42",
                   metrics={"reflex_action": 42, "reflex_conf": 0.91, "ms": 20.0})
    assert d["metrics"]["reflex_action"] == 42
    assert deed.verify(d, pub, capability=cap, input_text="disk 97%", output_text="action=42")["ok"]
