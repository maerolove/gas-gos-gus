# GRACE-MARKUP: v21.0
# MODULE: runner
# PURPOSE: Исполнение контейнер-артефакта с лимитами и хешами результата; политика fail-closed.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: hashlib, os, shutil, subprocess, time, pathlib, typing, artifacts

"""Исполнение контейнер-артефакта с лимитами и хешами результата.

Политика fail-closed (T1):
- mode='auto'|'docker' — только docker; нет CLI, ошибка запуска загрузчика,
  exit≠0 или неопределённый образ → {"ok": False, "code": "sandbox_unavailable"};
  таймаут загрузки/исполнения → {"ok": False, "code": "timeout"};
- mode='local-unsafe' — исполнение на хосте ТОЛЬКО при GAS_RUNNER_ALLOW_LOCAL=1
  (доверенный CLI / локальный тестовый профиль), иначе mode_denied; в результате
  и метриках пишется mode="local-unsafe";
- любой другой mode (включая прежний "local") → mode_denied;
- сеть: только "none"; "bridge" допустим лишь при allow_bridge=True, иначе network_denied.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import artifacts

MAX_OUTPUT = 65536
LOCAL_MODE = "local-unsafe"
LOCAL_ENV = "GAS_RUNNER_ALLOW_LOCAL"


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _have_docker() -> bool:
    return shutil.which("docker") is not None


def _resolve_mode(mode: str) -> Optional[str]:
    """Разрешает режим исполнения по политике fail-closed.

    @belief [INVARIANT] auto/docker НИКОГДА не откатываются в local-unsafe.
    @belief [PRECONDITION] локальный запуск требует и mode='local-unsafe', и ENV GAS_RUNNER_ALLOW_LOCAL=1.
    @return 'docker' | 'local-unsafe' | None (None означает отказ mode_denied).
    """
    if mode in ("auto", "docker"):
        return "docker"
    if mode == LOCAL_MODE and os.environ.get(LOCAL_ENV) == "1":
        return LOCAL_MODE
    return None


def _docker_load(blob: Path, timeout: float) -> Dict[str, Any]:
    """Загружает образ из blob в docker.

    @belief [POSTCONDITION] при любом отказе (нет CLI, OSError, exit≠0, нет строки
        "Loaded image:", пустое имя образа) полезная нагрузка не исполняется.
    @return {"ok": True, "image": <имя образа>} либо {"ok": False, "code": <код отказа>}.
    """
    if not _have_docker():
        return {"ok": False, "code": "sandbox_unavailable"}
    try:
        load = subprocess.run(["docker", "load", "-i", str(blob)], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": "timeout"}
    except OSError:
        return {"ok": False, "code": "sandbox_unavailable"}
    if load.returncode != 0:
        return {"ok": False, "code": "sandbox_unavailable"}
    for line in (load.stdout or b"").decode("utf-8", "ignore").splitlines():
        if line.startswith("Loaded image:"):
            image = line.split("Loaded image:", 1)[1].strip()
            if image:
                return {"ok": True, "image": image}
    return {"ok": False, "code": "sandbox_unavailable"}


def run(digest: str, args: Optional[List[str]] = None, limits: Optional[Dict[str, Any]] = None,
        network: str = "none", allow_bridge: bool = False,
        root: Optional[Path] = None, mode: str = "auto") -> Dict[str, Any]:
    """Исполняет артефакт по digest с лимитами; при отказе возвращает детерминированный код.

    @belief [INVARIANT] отказ политики/песочницы не запускает полезную нагрузку.
    @belief [POSTCONDITION] при успехе в результате есть mode: "docker" | "local-unsafe".
    @return словарь результата: ok, exit_code, digest, stdout_hash, stderr_hash,
        elapsed_ms, mode; при отказе — {"ok": False, "code": <код>}.
    """
    args = list(args or [])
    limits = limits or {}
    if network != "none" and not (network == "bridge" and allow_bridge):
        return {"ok": False, "code": "network_denied"}

    resolved = _resolve_mode(mode)
    if resolved is None:
        return {"ok": False, "code": "mode_denied"}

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

    timeout = float(limits.get("ms", 60000)) / 1000.0
    img = str(man.get("id") or f"gas-artifact:{actual[:12]}")

    if resolved == "docker":
        loaded = _docker_load(bp, timeout)
        if not loaded.get("ok"):
            return {"ok": False, "code": loaded.get("code", "sandbox_unavailable")}
        img = loaded["image"]
        cmd = ["docker", "run", "--rm", "--network", "none" if network == "none" else "bridge",
               "--memory", f"{int(limits.get('ram_mb', 512))}m",
               "--cpus", str(limits.get("cpu", 1)), img, *entry, *args]
    else:
        cmd = [*entry, *args]

    t0 = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        out, err, code = proc.stdout, proc.stderr, proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        err = exc.stderr or b""
        code = 124
        timed_out = True
    except OSError:
        return {"ok": False, "code": "sandbox_unavailable"}

    elapsed = int((time.time() - t0) * 1000)
    res = {
        "ok": code == 0,
        "exit_code": code,
        "digest": actual,
        "stdout_hash": _hash(out[:MAX_OUTPUT]),
        "stderr_hash": _hash(err[:MAX_OUTPUT]),
        "elapsed_ms": elapsed,
        "mode": resolved,
    }
    if timed_out:
        res["code"] = "timeout"
        res["ok"] = False
    return res
