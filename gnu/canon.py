"""Канонический JSON и хеши. Один формат на все артефакты протокола."""
from __future__ import annotations

import hashlib
import json
from typing import Any


def canon(obj: Any) -> bytes:
    """Каноническое представление: сортировка ключей, без пробелов, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(obj: Any) -> str:
    return sha256(canon(obj))
