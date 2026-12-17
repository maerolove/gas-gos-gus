# GRACE-MARKUP: v21.0
# MODULE: modules
# PURPOSE: Реестр модулей GOS: id, type, base_model, sha256, license, size, status.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: json, pathlib, typing, 

"""Реестр модулей GOS: id, type, base_model, sha256, license, size, status."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .artifacts import license_allowed

ROOT = Path(__file__).resolve().parent.parent / "data" / "modules"
REQUIRED = ["id", "type", "sha256", "license", "size"]
ALLOWED_TYPES = {"lora", "lang", "memory", "tool", "interface", "weight"}
STATUSES = {"installed", "available", "disabled"}


class ModuleError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _file(root: Optional[Path] = None) -> Path:
    base = Path(root) if root else ROOT
    base.mkdir(parents=True, exist_ok=True)
    return base / "modules.json"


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


def register(module: Dict[str, Any], root: Optional[Path] = None,
             contour: str = "pilot") -> Dict[str, Any]:
    for k in REQUIRED:
        if not module.get(k):
            raise ModuleError("bad_module", f"missing {k}")
    if module["type"] not in ALLOWED_TYPES:
        raise ModuleError("bad_module", f"type {module['type']}")
    if not license_allowed(str(module["license"]), contour):
        raise ModuleError("license_denied", str(module["license"]))

    data = _load(root)
    mid = str(module["id"])
    entry = dict(module)
    entry.setdefault("status", "available")
    entry["status"] = entry["status"] if entry["status"] in STATUSES else "available"
    data[mid] = entry
    _save(data, root)
    return entry


def list_all(root: Optional[Path] = None, type_: Optional[str] = None,
             status: Optional[str] = None) -> List[Dict[str, Any]]:
    rows = list(_load(root).values())
    if type_:
        rows = [r for r in rows if r.get("type") == type_]
    if status:
        rows = [r for r in rows if r.get("status") == status]
    return sorted(rows, key=lambda r: str(r.get("id")))


def get(mid: str, root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    return _load(root).get(mid)


def set_status(mid: str, status: str, root: Optional[Path] = None) -> Dict[str, Any]:
    if status not in STATUSES:
        raise ModuleError("bad_status", status)
    data = _load(root)
    if mid not in data:
        raise ModuleError("module_missing", mid)
    data[mid]["status"] = status
    _save(data, root)
    return data[mid]


def remove(mid: str, root: Optional[Path] = None) -> bool:
    data = _load(root)
    if mid in data:
        del data[mid]
        _save(data, root)
        return True
    return False


def compatible(module: Dict[str, Any], base_model: Optional[str]) -> bool:
    """Совместимость модуля с базовой моделью: base_model отсутствует или совпадает."""
    bm = module.get("base_model")
    if not bm or not base_model:
        return True
    return str(bm) == str(base_model)


def verify_sha256(module: Dict[str, Any], blob: bytes) -> bool:
    """Проверка файла модуля по sha256 (формат: hex или sha256:hex)."""
    import hashlib as _h
    want = str(module.get("sha256", "")).split(":")[-1].lower()
    return bool(want) and _h.sha256(blob).hexdigest() == want


def hot_swap(mid: str, root: Optional[Path] = None, base_model: Optional[str] = None) -> Dict[str, Any]:
    """Активировать модуль (status=installed), отключив прежний установленный того же типа."""
    data = _load(root)
    m = data.get(mid)
    if not m:
        raise ModuleError("module_missing", mid)
    if not compatible(m, base_model):
        raise ModuleError("base_model_mismatch", f"{m.get('base_model')} != {base_model}")
    mtype = m.get("type")
    for k, v in data.items():
        if k != mid and v.get("type") == mtype and v.get("status") == "installed":
            v["status"] = "disabled"
    m["status"] = "installed"
    _save(data, root)
    return m
