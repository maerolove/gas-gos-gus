# GRACE-MARKUP: v21.0
# MODULE: reflex
# PURPOSE: Адаптер рефлекторного ядра GOS-1 (если веса доступны локально).
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: os, sys, threading, pathlib, typing, gos1_core

"""Адаптер рефлекторного ядра GOS-1 (если веса доступны локально).

Ядро: OLMo-1B, 35 МБ, решение без генерации текста.
Путь к релизу задаётся переменной GAS_REFLEX_DIR.
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path
from typing import Any, Optional

_DEFAULT = Path("gos1_release")  # локальный каталог релиза (или GAS_REFLEX_DIR)
_core = None
_lock = threading.Lock()


def _dir() -> Path:
    return Path(os.environ.get("GAS_REFLEX_DIR", str(_DEFAULT)))


def available() -> bool:
    d = _dir()
    return (d / "weights" / "olmo_sys1_core.npz").exists() and (d / "gos1_core.py").exists()


def _load():
    global _core
    with _lock:
        if _core is not None:
            return _core
        d = _dir()
        if not available():
            raise RuntimeError(f"reflex core not found in {d}")
        sys.path.insert(0, str(d))
        from gos1_core import GNUSystem1Core  # type: ignore

        _core = GNUSystem1Core(weights_path=str(d / "weights" / "olmo_sys1_core.npz"))
        return _core


def infer(payload: Any) -> dict:
    core = _load()
    action, conf, ms = core.infer(payload)
    return {"action": int(action), "confidence": float(conf), "ms": float(ms)}


def status() -> dict:
    if not available():
        return {"available": False, "dir": str(_dir())}
    return {"available": True, "dir": str(_dir()), "loaded": _core is not None}
