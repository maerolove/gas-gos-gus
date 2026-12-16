# GRACE-MARKUP: v21.0
# MODULE: capability
# PURPOSE: Capability: подписанное поручение с аттенюацией, TTL и nonce.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, uuid, typing, cryptography, 

"""Capability: подписанное поручение с аттенюацией, TTL и nonce."""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canon import canon, digest
from .keys import ALG, key_id, sign, verify_sig

ALLOWED_ACTIONS = ("infer", "summarize", "ocr", "transcribe", "docs", "reflex")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _parse(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _iso(ts: dt.datetime) -> str:
    return ts.replace(microsecond=0).isoformat()


def issue(
    priv: Ed25519PrivateKey,
    *,
    subject: str,
    audience: str,
    action: str,
    resource: Optional[Dict[str, Any]] = None,
    limits: Optional[Dict[str, Any]] = None,
    ttl_sec: int = 900,
    parent: Optional[Dict[str, Any]] = None,
    nonce: Optional[str] = None,
) -> Dict[str, Any]:
    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"action must be one of {ALLOWED_ACTIONS}")
    now = _now()
    cap: Dict[str, Any] = {
        "v": 1,
        "issuer": key_id(priv.public_key()),
        "subject": subject,
        "audience": audience,
        "action": action,
        "resource": resource or {},
        "limits": limits or {},
        "not_before": _iso(now - dt.timedelta(seconds=1)),
        "expires_at": _iso(now + dt.timedelta(seconds=ttl_sec)),
        "nonce": nonce or str(uuid.uuid4()),
        "parent": digest(parent) if parent else None,
        "alg": {"sig": ALG},
    }
    cap["sig"] = sign(priv, canon(cap))
    return cap


def _limits_ok(child: Dict[str, Any], parent: Dict[str, Any]) -> bool:
    for k, v in child.items():
        if k not in parent:
            continue
        pv = parent[k]
        if isinstance(v, (int, float)) and isinstance(pv, (int, float)) and v > pv:
            return False
        if isinstance(v, str) and isinstance(pv, str) and v != pv:
            return False
    return True


def verify(
    cap: Dict[str, Any],
    issuer_pub: Ed25519PublicKey,
    *,
    now: Optional[dt.datetime] = None,
    audience: Optional[str] = None,
    parent: Optional[Dict[str, Any]] = None,
    seen_nonces: Optional[set[str]] = None,
) -> Dict[str, Any]:
    """Возвращает {'ok': bool, 'reason': str}. Fail closed."""
    now = now or _now()
    body = {k: v for k, v in cap.items() if k != "sig"}
    if body.get("v") != 1 or body.get("alg", {}).get("sig") != ALG:
        return {"ok": False, "reason": "bad_version_or_alg"}
    if body["issuer"] != key_id(issuer_pub):
        return {"ok": False, "reason": "issuer_mismatch"}
    if not verify_sig(issuer_pub, cap.get("sig", ""), canon(body)):
        return {"ok": False, "reason": "bad_signature"}
    try:
        nb = _parse(body["not_before"])
        exp = _parse(body["expires_at"])
    except Exception:
        return {"ok": False, "reason": "bad_time"}
    if now < nb:
        return {"ok": False, "reason": "not_yet_valid"}
    if now > exp:
        return {"ok": False, "reason": "expired"}
    if audience and body.get("audience") != audience:
        return {"ok": False, "reason": "wrong_audience"}
    if seen_nonces is not None and body.get("nonce") in seen_nonces:
        return {"ok": False, "reason": "replay"}
    if parent is not None:
        if body.get("parent") != digest(parent):
            return {"ok": False, "reason": "parent_mismatch"}
        if not _limits_ok(body.get("limits", {}), parent.get("limits", {})):
            return {"ok": False, "reason": "wider_than_parent"}
    return {"ok": True, "reason": "ok"}
