"""Локальный запуск GAS-бота: читает .env (GAS_BOT_TOKEN, GAS_API) и стартует gas_bot.py."""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
env_file = ROOT / ".env"
if env_file.exists():
    for ln in env_file.read_text(encoding="utf-8-sig").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

sys.path.insert(0, str(ROOT))
runpy.run_path(str(ROOT / "bot" / "gas_bot.py"), run_name="__main__")
