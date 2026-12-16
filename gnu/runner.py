# GRACE-MARKUP: v21.0
# MODULE: runner
# PURPOSE: Исполнение контейнер-артефакта с лимитами и хешами результата.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: hashlib, shutil, subprocess, time, pathlib, typing, 

"""Исполнение контейнер-артефакта с лимитами и хешами результата."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import artifacts

MAX_OUTPUT = 65536


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _have_docker() -> bool:
    return shutil.which("docker") is not None


def run(digest: str, args: Optional[List[str]] = None, limits: Optional[Dict[str, Any]] = None,
        network: str = "none", allow_bridge: bool = False,
        root: Optional[Path] = None, mode: str = "auto") -> Dict[str, Any]:
    args = args or []
    limits = limits or {}
    if network == "bridge" and not allow_bridge:
        return {"ok": False, "code": "network_denied"}

    man = artifacts.get(digest, root)
    if not man:
        return {"ok": False, "code": "artifact_missing"}

    bp = artifacts.blob_path(digest, root)
    if not bp.exists():
        return {"ok": False, "code": "artifact_missing"}

    data = bp.read_bytes()
    actual = _hash(data)
    if actual != str(digest).replace("sha256:", ""):
        return {"ok": False, "code": "artifact_digest_mismatch"}

    entry = list(man.get("entrypoint") or [])
    if not entry:
        return {"ok": False, "code": "bad_manifest", "detail": "entrypoint"}

    use_docker = (mode == "docker") or (mode == "auto" and _have_docker())
    timeout = float(limits.get("ms", 60000)) / 1000.0
    img = str(man.get("id") or f"gas-artifact:{actual[:12]}")

    t0 = time.time()
    try:
        if use_docker:
            load = subprocess.run(["docker", "load", "-i", str(bp)], capture_output=True, timeout=timeout)
            if load.returncode != 0:
                use_docker = False
            else:
                for line in load.stdout.decode("utf-8", "ignore").splitlines():
                    if line.startswith("Loaded image:"):
                        img = line.split("Loaded image:", 1)[1].strip()
        if use_docker:
            cmd = ["docker", "run", "--rm", "--network", "none" if network == "none" else "bridge",
                   "--memory", f"{int(limits.get('ram_mb', 512))}m",
                   "--cpus", str(limits.get("cpu", 1)), img, *entry, *args]
        else:
            cmd = [*entry, *args]
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        out, err, code = proc.stdout, proc.stderr, proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        err = exc.stderr or b""
        code = 124
        timed_out = True

    elapsed = int((time.time() - t0) * 1000)
    res = {
        "ok": code == 0,
        "exit_code": code,
        "digest": actual,
        "stdout_hash": _hash(out[:MAX_OUTPUT]),
        "stderr_hash": _hash(err[:MAX_OUTPUT]),
        "elapsed_ms": elapsed,
        "mode": "docker" if use_docker else "local",
    }
    if timed_out:
        res["code"] = "timeout"
        res["ok"] = False
    return res
