# GRACE-MARKUP: v21.0
# MODULE: verify
# PURPOSE: Офлайн-верификатор артефактов (CLI).
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: argparse, json, sys, typing, 

"""Офлайн-верификатор артефактов (CLI).

Примеры:
  python -m gnu.verify manifest --file manifest.json --pub <b64>
  python -m gnu.verify cap --file cap.json --pub <b64>
  python -m gnu.verify deed --file deed.json --pub <b64> --cap cap.json
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict

from . import capability as cap_mod
from . import deed as deed_mod
from . import manifest as man_mod
from .keys import load_public


def _read(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gnu.verify")
    ap.add_argument("kind", choices=["manifest", "cap", "deed"])
    ap.add_argument("--file", required=True)
    ap.add_argument("--pub", required=True, help="base64 public key")
    ap.add_argument("--cap", help="capability json for deed verification")
    args = ap.parse_args(argv)

    pub = load_public(args.pub)
    obj = _read(args.file)

    if args.kind == "manifest":
        ok = man_mod.verify(obj, pub)
        print("OK" if ok else "FAIL")
        return 0 if ok else 1
    if args.kind == "cap":
        res = cap_mod.verify(obj, pub)
        print(res["reason"])
        return 0 if res["ok"] else 1

    cap = _read(args.cap) if args.cap else None
    res = deed_mod.verify(obj, pub, capability=cap)
    print(res["reason"])
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
