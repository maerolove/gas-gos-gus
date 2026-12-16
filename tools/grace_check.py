"""Проверка GRACE-разметки (VAIB Markup Standard v21.0) в модулях проекта.

Использование: python tools/grace_check.py
Код возврата 0 — все модули размечены; 1 — есть пропуски.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = ("GRACE-MARKUP: v21.0", "MODULE:", "PURPOSE:", "CONTRACT:", "DEPENDENCIES:")


def check() -> list[str]:
    problems: list[str] = []
    for base in (ROOT / "gnu", ROOT / "business"):
        for f in sorted(base.glob("*.py")):
            if f.name == "__init__.py":
                continue
            head = f.read_text(encoding="utf-8")[:600]
            missing = [tag for tag in REQUIRED if tag not in head]
            if missing:
                problems.append(f"{f.relative_to(ROOT)}: missing {', '.join(missing)}")
    return problems


def main() -> int:
    problems = check()
    if problems:
        print("GRACE check: FAIL")
        for p in problems:
            print(" -", p)
        return 1
    print("GRACE check: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
