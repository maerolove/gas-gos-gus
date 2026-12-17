"""A68: boot contract в манифесте узла (kind, boot_ms, supervisor)."""
from __future__ import annotations

import pytest

from gnu import keys, manifest


def test_manifest_with_kernel_kind_and_boot_ms():
    priv, pub = keys.new_keypair()
    m = manifest.build(priv, node_id="node:wasm-1", kernel_kind="wasm-core", boot_ms=42, supervisor="start_node")
    assert manifest.verify(m, pub)
    assert m["kernel"] == {"kind": "wasm-core", "abi": 1, "boot_ms": 42, "supervisor": "start_node"}


def test_manifest_rejects_unknown_kernel_kind():
    priv, _ = keys.new_keypair()
    with pytest.raises(ValueError):
        manifest.build(priv, kernel_kind="bogus-core")
