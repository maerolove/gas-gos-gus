# GRACE-MARKUP: v21.0
# MODULE: manifest
# PURPOSE: Манифест узла: самоописание железа и среды, подписанное ключом узла.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, typing, cryptography, 

"""Манифест узла: самоописание железа и среды, подписанное ключом узла."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canon import canon
from .keys import ALG, key_id, sign, verify_sig

TRUST_LEVELS = ("self-asserted", "hardware-attested")
KERNEL_KINDS = ("asm-core", "wasm-core", "oci-core", "vm-core", "ns-core")


def build(
    priv: Ed25519PrivateKey,
    *,
    cpu: str = "x86_64",
    cores: int = 4,
    mem_mb: int = 8192,
    accel: list[str] | None = None,
    interfaces: list[str] | None = None,
    os_kind: str = "gasd",
    os_version: str = "0.1",
    models: list[dict[str, str]] | None = None,
    env: list[str] | None = None,
    artifacts: list[str] | None = None,
    display: dict | None = None,
    trust: str = "self-asserted",
    node_id: str | None = None,
    kernel_kind: str | None = None,
    boot_ms: int | None = None,
    supervisor: str | None = None,
) -> Dict[str, Any]:
    if trust not in TRUST_LEVELS:
        raise ValueError("trust must be self-asserted or hardware-attested")
    pub = priv.public_key()
    body = {
        "v": 1,
        "node_id": node_id or key_id(pub),
        "issued_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "alg": {"sig": ALG, "hash": "sha256"},
        "trust": trust,
        "cpu": {"arch": cpu, "cores": cores},
        "mem_mb": mem_mb,
        "accel": accel or [],
        "interfaces": interfaces or ["eth"],
        "os": {"kind": os_kind, "version": os_version},
        "models": models or [],
        "env": env or [],
        "artifacts": artifacts or [],
        "display": display or {},
    }
    if kernel_kind is not None:
        if kernel_kind not in KERNEL_KINDS:
            raise ValueError("unknown kernel kind")
        body["kernel"] = {"kind": kernel_kind, "abi": 1}
        if boot_ms is not None:
            body["kernel"]["boot_ms"] = int(boot_ms)
        if supervisor:
            body["kernel"]["supervisor"] = supervisor
    body["sig"] = sign(priv, canon(body))
    return body


def verify(manifest: Dict[str, Any], pub: Ed25519PublicKey) -> bool:
    body = {k: v for k, v in manifest.items() if k != "sig"}
    if body.get("v") != 1 or body.get("alg", {}).get("sig") != ALG:
        return False
    if body.get("trust") not in TRUST_LEVELS:
        return False
    return verify_sig(pub, manifest.get("sig", ""), canon(body))
