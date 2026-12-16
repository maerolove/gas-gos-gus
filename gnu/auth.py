# GRACE-MARKUP: v21.0
# MODULE: auth
# PURPOSE: Авторизация узла/пользователя: IdP + subject + TTL, подписанный токен.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: base64, datetime, json, typing, cryptography, 

"""Авторизация узла/пользователя: IdP + subject + TTL, подписанный токен."""
from __future__ import annotations

import base64
import datetime as dt
import json
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canon import canon, digest
from .keys import ALG, sign, verify_sig

LEVELS = {"guest": 0, "device": 1, "owner": 2, "org": 3, "admin": 4}


def issue(priv: Ed25519PrivateKey, idp: str, subject: str, ttl_s: int = 3600, level: str = "owner") -> str:
    if level not in LEVELS:
        raise ValueError("unknown level")
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    body: Dict[str, Any] = {
        "v": 1,
        "idp": idp,
        "subject": subject,
        "level": level,
        "lvl": LEVELS[level],
        "issued_at": now.isoformat(),
        "expires_at": (now + dt.timedelta(seconds=ttl_s)).isoformat(),
        "alg": {"sig": ALG},
    }
    body["sig"] = sign(priv, canon(body))
    return base64.urlsafe_b64encode(json.dumps(body).encode()).decode()


def verify(pub: Ed25519PublicKey, token: str) -> Dict[str, Any]:
    try:
        body = json.loads(base64.urlsafe_b64decode(token.encode()))
    except Exception:
        return {"ok": False, "reason": "bad_token"}
    sig = body.pop("sig", "")
    if body.get("alg", {}).get("sig") != ALG:
        return {"ok": False, "reason": "bad_alg"}
    if not verify_sig(pub, sig, canon(body)):
        return {"ok": False, "reason": "bad_signature"}
    try:
        exp = dt.datetime.fromisoformat(body["expires_at"])
    except Exception:
        return {"ok": False, "reason": "bad_time"}
    if dt.datetime.now(dt.timezone.utc) > exp:
        return {"ok": False, "reason": "expired"}
    return {"ok": True, "subject": body.get("subject"), "level": body.get("level"), "lvl": body.get("lvl")}


def require(token: Optional[str], pub: Ed25519PublicKey, min_level: int = 2) -> Dict[str, Any]:
    if not token:
        return {"ok": False, "reason": "no_token"}
    res = verify(pub, token)
    if not res["ok"]:
        return res
    if int(res.get("lvl", 0)) < min_level:
        return {"ok": False, "reason": "insufficient_level"}
    return res
