# GRACE-MARKUP: v21.0
# MODULE: status
# PURPOSE: Status list: подписанный список отозванных ключей и capability (офлайн-проверка).
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, typing, cryptography, 

"""Status list: подписанный список отозванных ключей и capability (офлайн-проверка)."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, Iterable, Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canon import canon
from .keys import ALG, key_id, sign, verify_sig

MAX_STALE_DEFAULT = 259200  # 72 часа


def build(
    priv: Ed25519PrivateKey,
    *,
    seq: int,
    revoked: Iterable[str] = (),
    issued_at: Optional[dt.datetime] = None,
    ttl_sec: int = 86400,
) -> Dict[str, Any]:
    issued = (issued_at or dt.datetime.now(dt.timezone.utc)).replace(microsecond=0)
    body = {
        "v": 1,
        "issuer": key_id(priv.public_key()),
        "seq": seq,
        "issued_at": issued.isoformat(),
        "expires_at": (issued + dt.timedelta(seconds=ttl_sec)).isoformat(),
        "revoked": sorted(set(revoked)),
        "alg": {"sig": ALG},
    }
    body["sig"] = sign(priv, canon(body))
    return body


def verify(
    status: Dict[str, Any],
    issuer_pub: Ed25519PublicKey,
    *,
    now: Optional[dt.datetime] = None,
    known_seq: Optional[int] = None,
    max_stale_sec: int = MAX_STALE_DEFAULT,
) -> Dict[str, Any]:
    """Fail closed: любая неопределённость -> ok=False."""
    now = now or dt.datetime.now(dt.timezone.utc)
    body = {k: v for k, v in status.items() if k != "sig"}
    if body.get("v") != 1 or body.get("alg", {}).get("sig") != ALG:
        return {"ok": False, "reason": "bad_version_or_alg"}
    if body.get("issuer") != key_id(issuer_pub):
        return {"ok": False, "reason": "issuer_mismatch"}
    if not verify_sig(issuer_pub, status.get("sig", ""), canon(body)):
        return {"ok": False, "reason": "bad_signature"}
    try:
        issued = dt.datetime.fromisoformat(body["issued_at"])
        expires = dt.datetime.fromisoformat(body["expires_at"])
    except Exception:
        return {"ok": False, "reason": "bad_time"}
    if now > expires:
        return {"ok": False, "reason": "expired_list"}
    if (now - issued).total_seconds() > max_stale_sec:
        return {"ok": False, "reason": "stale_status"}
    if known_seq is not None and int(body.get("seq", 0)) < known_seq:
        return {"ok": False, "reason": "status_rollback"}
    return {"ok": True, "reason": "ok", "seq": body.get("seq"), "revoked": set(body.get("revoked", []))}


def is_revoked(status_result: Dict[str, Any], *ids: str) -> bool:
    if not status_result.get("ok"):
        return True  # fail closed
    revoked = status_result.get("revoked", set())
    return any(i in revoked for i in ids if i)
