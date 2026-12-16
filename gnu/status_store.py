# GRACE-MARKUP: v21.0
# MODULE: status_store
# PURPOSE: Хранилище status list + проверка отзыва для задач.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, json, pathlib, typing, , os

"""Хранилище status list + проверка отзыва для задач."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, Optional

from . import status as status_mod
from .keys import Ed25519PublicKey

ROOT = Path(__file__).resolve().parent.parent / "data"
MAX_STALE = 72 * 3600


def _path(root: Optional[Path] = None) -> Path:
    base = Path(root) if root else ROOT
    base.mkdir(parents=True, exist_ok=True)
    return base / "status.json"


def load(root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    p = _path(root)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def publish(status: Dict[str, Any], pub: Ed25519PublicKey, root: Optional[Path] = None) -> Dict[str, Any]:
    current = load(root)
    known_seq = int(current["seq"]) if current else None
    chk = status_mod.verify(status, pub, known_seq=known_seq, max_stale_sec=MAX_STALE)
    if not chk.get("ok"):
        return {"ok": False, "reason": chk.get("reason")}
    _path(root).write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "seq": status["seq"]}


def check(subject: Optional[str], root: Optional[Path] = None,
          required: Optional[bool] = None) -> Dict[str, Any]:
    """Разрешено ли субъекту действовать: отозван / список устарел.

    required=True — список обязателен (B2G-контур): его отсутствие = отказ.
    По умолчанию берётся из env GAS_REQUIRE_STATUS (0/1).
    """
    import os
    if required is None:
        required = os.environ.get("GAS_REQUIRE_STATUS", "0") == "1"

    st = load(root)
    if not st:
        if required:
            return {"ok": False, "reason": "no_status_list"}
        return {"ok": True, "reason": "no_status_list"}
    try:
        issued = dt.datetime.fromisoformat(st["issued_at"])
    except Exception:  # noqa: BLE001
        return {"ok": False, "reason": "bad_status_list"}
    age = (dt.datetime.now(dt.timezone.utc) - issued).total_seconds()
    if age > MAX_STALE:
        return {"ok": False, "reason": "stale_status_list", "age_sec": int(age)}
    if subject and subject in (st.get("revoked") or []):
        return {"ok": False, "reason": "revoked"}
    return {"ok": True, "reason": "ok", "seq": st.get("seq")}
