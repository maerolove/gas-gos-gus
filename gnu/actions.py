# GRACE-MARKUP: v21.0
# MODULE: actions
# PURPOSE: Реестр типизированных действий GOS-core v0.1: JSON Schema-минимум, dry-run, уровни A0–A4.
# CONTRACT: неизвестное действие → unknown_action; нет слота → missing_slot (исполнения нет); не хватает уровня → denied; dry-run → needs_confirmation.
# DEPENDENCIES: typing

"""Реестр типизированных действий GOS-core v0.1.

Правила (docs/07-gos-core.md):
- нет слота — нет исполнения (missing_slot);
- права A0–A4 (level 0..4);
- для опасных действий обязателен dry-run (подтверждение confirmed=True);
- отказ детерминирован (коды unknown_action / missing_slot / denied / bad_type / needs_confirmation).
"""
from __future__ import annotations

from typing import Any

LEVEL_NAMES = {0: "A0", 1: "A1", 2: "A2", 3: "A3", 4: "A4"}

ACTIONS: dict[str, dict[str, Any]] = {
    "echo": {
        "id": "echo", "level": 0, "required": ["text"],
        "schema": {"text": "str"}, "dry_run": False,
        "limits": {"ms": 1000, "mem_mb": 64}, "runner": "local",
    },
    "summarize": {
        "id": "summarize", "level": 1, "required": ["text"],
        "schema": {"text": "str", "max_sentences": "int"}, "dry_run": False,
        "limits": {"ms": 3000, "mem_mb": 256}, "runner": "local",
    },
    "docs.build": {
        "id": "docs.build", "level": 2, "required": ["title", "sections"],
        "schema": {"title": "str", "sections": "list"}, "dry_run": False,
        "limits": {"ms": 5000, "mem_mb": 256}, "runner": "local",
    },
    "delete_artifact": {
        "id": "delete_artifact", "level": 3, "required": ["digest"],
        "schema": {"digest": "str"}, "dry_run": True,
        "limits": {"ms": 2000, "mem_mb": 64}, "runner": "local",
    },
}

_TYPE_MAP = {"str": str, "int": int, "list": list, "dict": dict, "float": float, "bool": bool}


def list_actions() -> list[dict[str, Any]]:
    """Список действий (без схемы типов, публичная сводка)."""
    return [{
        "id": a["id"], "level": LEVEL_NAMES[a["level"]], "required": a["required"],
        "dry_run": a["dry_run"], "runner": a["runner"], "limits": a["limits"],
    } for a in ACTIONS.values()]


def get(action_id: str) -> dict[str, Any] | None:
    return ACTIONS.get(action_id)


def validate(action_id: str, payload: dict[str, Any] | None, level: int, confirmed: bool = False) -> dict[str, Any]:
    """Проверить действие без исполнения. Возвращает {ok, ...} с детерминированным кодом отказа."""
    act = ACTIONS.get(action_id)
    if not act:
        return {"ok": False, "code": "unknown_action"}
    if int(level) < act["level"]:
        return {"ok": False, "code": "denied", "required": LEVEL_NAMES[act["level"]]}
    payload = payload or {}
    missing = [f for f in act["required"] if f not in payload or payload[f] in (None, "")]
    if missing:
        return {"ok": False, "code": "missing_slot", "missing": missing}
    for field, tname in act.get("schema", {}).items():
        if field in payload and payload[field] is not None:
            expected = _TYPE_MAP.get(tname)
            if expected is not None and not isinstance(payload[field], expected):
                return {"ok": False, "code": "bad_type", "field": field, "expected": tname}
    if act.get("dry_run") and not confirmed:
        return {"ok": True, "dry_run": True, "code": "needs_confirmation", "action": action_id}
    return {"ok": True, "dry_run": False, "action": action_id}


def run(action_id: str, payload: dict[str, Any] | None, level: int, confirmed: bool = False) -> dict[str, Any]:
    """Проверить и выполнить безопасное действие (v0.1: echo, summarize). Опасные/неведомые — отказ."""
    res = validate(action_id, payload, level, confirmed)
    if not res.get("ok") or res.get("dry_run"):
        return res
    payload = payload or {}
    if action_id == "echo":
        return {"ok": True, "action": "echo", "result": payload.get("text", "")}
    if action_id == "summarize":
        from business.summary import summarize
        return {"ok": True, "action": "summarize",
                "result": summarize(payload["text"], int(payload.get("max_sentences") or 3))}
    if action_id == "docs.build":
        import hashlib
        from business.docs_gen import build_docx
        spec = {"title": payload.get("title", "Документ"), "subtitle": payload.get("subtitle", ""),
                "sections": payload.get("sections", [])}
        blob = build_docx(spec)
        return {"ok": True, "action": "docs.build",
                "result": {"bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}}
    return {"ok": False, "code": "not_implemented", "action": action_id}
