# GRACE-MARKUP: v21.0
# MODULE: invites
# PURPOSE: Инвайты: одноразовый код, которым подключают новую ноду в сеть.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, json, secrets, pathlib, typing

"""Инвайты: одноразовый код, которым подключают новую ноду в сеть."""
from __future__ import annotations

import datetime as dt
import json
import secrets
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent / "data" / "invites"
LEVELS = {"guest": 0, "device": 1, "owner": 2, "org": 3, "admin": 4}
DEFAULT_TTL = 24 * 3600


def _file(root: Optional[Path] = None) -> Path:
    base = Path(root) if root else ROOT
    base.mkdir(parents=True, exist_ok=True)
    return base / "invites.json"


def _load(root: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    p = _file(root)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save(data: Dict[str, Dict[str, Any]], root: Optional[Path] = None) -> None:
    _file(root).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def create(level: str = "owner", ttl_sec: int = DEFAULT_TTL, subject: str | None = None,
           root: Optional[Path] = None) -> Dict[str, Any]:
    if level not in LEVELS:
        raise ValueError("bad_level")
    code = secrets.token_urlsafe(9)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    inv = {
        "code": code,
        "level": level,
        "subject": subject,
        "created_at": now.isoformat(),
        "expires_at": (now + dt.timedelta(seconds=ttl_sec)).isoformat(),
        "used_by": None,
    }
    data = _load(root)
    data[code] = inv
    _save(data, root)
    return inv


def peek(code: str, root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    inv = _load(root).get(code)
    if not inv:
        return None
    if inv.get("used_by"):
        return None
    try:
        if dt.datetime.now(dt.timezone.utc) > dt.datetime.fromisoformat(inv["expires_at"]):
            return None
    except Exception:  # noqa: BLE001
        return None
    return inv


def consume(code: str, node_id: str, root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    inv = peek(code, root)
    if not inv:
        return None
    data = _load(root)
    data[code]["used_by"] = node_id
    data[code]["used_at"] = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    _save(data, root)
    return data[code]
