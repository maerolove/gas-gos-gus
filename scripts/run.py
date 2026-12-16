"""Запуск бизнес-сервиса: python scripts/run.py [--port 8080]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    uvicorn.run("business.app:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
