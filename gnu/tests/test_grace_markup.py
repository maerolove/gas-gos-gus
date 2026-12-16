"""Тест: все модули gnu/ и business/ несут GRACE-заголовок v21.0."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.grace_check import check  # noqa: E402


def test_grace_markup_present():
    assert check() == []
