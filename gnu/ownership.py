# GRACE-MARKUP: v21.0
# MODULE: ownership
# PURPOSE: Реестр владения артефактами (оригинал один): token_id, owner, seq, подпись.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, json, uuid, pathlib, typing, 

"""Реестр владения артефактами (оригинал один): token_id, owner, seq, подпись.

Это не блокчейн: журнал владения ведёт узел и подписывает его ключом узла.
Каждая запись ссылается на предыдущую (prev_sig) — цепочка проверяется офлайн.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .canon import canon
from .keys import Ed25519PrivateKey, sign, verify_sig

ROOT = Path(__file__).resolve().parent.parent / "data" / "tokens"


class TokenError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _file(root: Optional[Path] = None) -> Path:
    base = Path(root) if root else ROOT
    base.mkdir(parents=True, exist_ok=True)
    return base / "tokens.json"


def _load(root: Optional[Path] = None) -> Dict[str, Any]:
    p = _file(root)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save(data: Dict[str, Any], root: Optional[Path] = None) -> None:
    _file(root).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _record(priv: Ed25519PrivateKey, body: Dict[str, Any]) -> Dict[str, Any]:
    b = dict(body)
    b["sig"] = sign(priv, canon(b))
    return b


def mint(priv: Ed25519PrivateKey, digest: str, owner: str,
         root: Optional[Path] = None) -> Dict[str, Any]:
    if not digest or not owner:
        raise TokenError("bad_mint", "digest and owner required")
    data = _load(root)
    tid = "tok:" + uuid.uuid4().hex[:12]
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    rec = _record(priv, {"token": tid, "digest": str(digest).replace("sha256:", ""),
                         "owner": owner, "seq": 1, "prev_sig": None, "at": now})
    data[tid] = {"token": tid, "digest": rec["digest"], "owner": owner, "seq": 1,
                 "history": [rec]}
    _save(data, root)
    return data[tid]


def transfer(priv: Ed25519PrivateKey, token_id: str, new_owner: str,
             root: Optional[Path] = None) -> Dict[str, Any]:
    data = _load(root)
    t = data.get(token_id)
    if not t:
        raise TokenError("token_missing", token_id)
    if not new_owner:
        raise TokenError("bad_owner")
    prev = t["history"][-1]
    rec = _record(priv, {"token": token_id, "digest": t["digest"], "owner": new_owner,
                         "seq": prev["seq"] + 1, "prev_sig": prev["sig"],
                         "at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()})
    t["history"].append(rec)
    t["owner"] = new_owner
    t["seq"] = rec["seq"]
    _save(data, root)
    return t


def get(token_id: str, root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    return _load(root).get(token_id)


def list_all(root: Optional[Path] = None) -> List[Dict[str, Any]]:
    return list(_load(root).values())


def verify(token: Dict[str, Any], pub) -> Dict[str, Any]:
    """Проверка цепочки: каждая запись подписана, seq растёт, prev_sig совпадает."""
    hist = token.get("history") or []
    if not hist:
        return {"ok": False, "reason": "empty"}
    prev_sig = None
    for i, rec in enumerate(hist):
        body = {k: v for k, v in rec.items() if k != "sig"}
        if not verify_sig(pub, rec.get("sig", ""), canon(body)):
            return {"ok": False, "reason": f"bad_sig_at_{i}"}
        if rec.get("seq") != i + 1:
            return {"ok": False, "reason": f"bad_seq_at_{i}"}
        if rec.get("prev_sig") != prev_sig:
            return {"ok": False, "reason": f"bad_chain_at_{i}"}
        prev_sig = rec["sig"]
    return {"ok": True, "owner": hist[-1]["owner"], "seq": hist[-1]["seq"]}
