# GRACE-MARKUP: v21.0
# MODULE: deed
# PURPOSE: «Дело»: подписанная квитанция выполнения с цепочкой prev.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, uuid, typing, cryptography, 

"""«Дело»: подписанная квитанция выполнения с цепочкой prev."""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canon import canon, digest, sha256
from .keys import ALG, key_id, sign, verify_sig


def build(
    priv: Ed25519PrivateKey,
    *,
    capability: Dict[str, Any],
    input_text: str,
    output_text: str,
    runtime: str = "gasd/business",
    weights_hash: str = "",
    prev: Optional[str] = None,
    metrics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cap_hash = digest(capability)
    body = {
        "v": 1,
        "deed_id": str(uuid.uuid4()),
        "capability_hash": cap_hash,
        "input_hash": sha256(input_text.encode()),
        "runtime_hash": sha256(runtime.encode()),
        "weights_hash": weights_hash or sha256(b"no-weights"),
        "output_hash": sha256(output_text.encode()),
        "executor": key_id(priv.public_key()),
        "started_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "metrics": metrics or {},
        "prev": prev,
        "alg": {"sig": ALG},
    }
    body["finished_at"] = body["started_at"]
    body["sig"] = sign(priv, canon(body))
    return body


def verify(
    deed: Dict[str, Any],
    executor_pub: Ed25519PublicKey,
    *,
    capability: Optional[Dict[str, Any]] = None,
    input_text: Optional[str] = None,
    output_text: Optional[str] = None,
) -> Dict[str, Any]:
    body = {k: v for k, v in deed.items() if k != "sig"}
    if body.get("v") != 1 or body.get("alg", {}).get("sig") != ALG:
        return {"ok": False, "reason": "bad_version_or_alg"}
    if not verify_sig(executor_pub, deed.get("sig", ""), canon(body)):
        return {"ok": False, "reason": "bad_signature"}
    if body.get("executor") != key_id(executor_pub):
        return {"ok": False, "reason": "executor_mismatch"}
    if capability is not None and body.get("capability_hash") != digest(capability):
        return {"ok": False, "reason": "capability_mismatch"}
    if input_text is not None and body.get("input_hash") != sha256(input_text.encode()):
        return {"ok": False, "reason": "input_mismatch"}
    if output_text is not None and body.get("output_hash") != sha256(output_text.encode()):
        return {"ok": False, "reason": "output_mismatch"}
    return {"ok": True, "reason": "ok"}
