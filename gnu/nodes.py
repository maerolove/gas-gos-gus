# GRACE-MARKUP: v21.0
# MODULE: nodes
# PURPOSE: Реестр узлов и очередь задач (MVP базового моста).
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, json, threading, uuid, pathlib, typing

"""Реестр узлов и очередь задач (MVP базового моста)."""
from __future__ import annotations

import datetime as dt
import json
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
FILE = DATA / "nodes.json"
_lock = threading.Lock()

_state: Dict[str, Any] = {"nodes": {}, "tasks": {}}


def _load() -> None:
    if FILE.exists():
        try:
            _state.update(json.loads(FILE.read_text(encoding="utf-8")))
        except Exception:
            pass


def _save() -> None:
    FILE.write_text(json.dumps(_state, ensure_ascii=False, indent=2), encoding="utf-8")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def register(node_id: str, manifest: Dict[str, Any], pub: str,
             subject: str | None = None) -> Dict[str, Any]:
    with _lock:
        _state["nodes"][node_id] = {
            "node_id": node_id,
            "manifest": manifest,
            "pub": pub,
            "subject": subject,
            "last_seen": _now(),
            "status": "online",
        }
        _save()
        return _state["nodes"][node_id]


def heartbeat(node_id: str) -> bool:
    with _lock:
        n = _state["nodes"].get(node_id)
        if not n:
            return False
        n["last_seen"] = _now()
        n["status"] = "online"
        _save()
        return True


def nodes() -> List[Dict[str, Any]]:
    with _lock:
        return list(_state["nodes"].values())


def add_task(kind: str, payload: str, subject: str | None = None, level: str | None = None,
             target_node: str | None = None) -> Dict[str, Any]:
    tid = str(uuid.uuid4())
    task = {"id": tid, "kind": kind, "payload": payload, "status": "queued",
            "created": _now(), "node_id": None, "subject": subject, "auth_level": level,
            "target_node": target_node, "claimed_by": None, "result": None}
    with _lock:
        _state["tasks"][tid] = task
        _save()
    return task


def get(node_id: str) -> Optional[Dict[str, Any]]:
    with _lock:
        return _state["nodes"].get(node_id)


def claim(node_id: str, subject: str | None = None) -> Optional[Dict[str, Any]]:
    with _lock:
        for t in _state["tasks"].values():
            if t["status"] != "queued":
                continue
            target = t.get("target_node")
            if target and target != node_id:
                continue
            t["status"] = "running"
            t["node_id"] = node_id
            t["claimed_by"] = subject
            t["claimed"] = _now()
            _save()
            return t
    return None


def update_task(task_id: str, **fields: Any) -> bool:
    with _lock:
        t = _state["tasks"].get(task_id)
        if not t:
            return False
        t.update({k: v for k, v in fields.items() if v is not None})
        _save()
        return True


def finish(task_id: str, output: str, ok: bool = True, node_id: str | None = None,
           metrics: Dict[str, Any] | None = None) -> str:
    with _lock:
        t = _state["tasks"].get(task_id)
        if not t:
            return "unknown"
        if not t.get("node_id"):
            return "not_claimed"
        if node_id and t["node_id"] != node_id:
            return "wrong_node"
        t["status"] = "done" if ok else "failed"
        t["result"] = output
        if metrics:
            t["metrics"] = metrics
        t["finished"] = _now()
        _save()
        return "ok"


def aggregate_metrics() -> Dict[str, Any]:
    """Сводка по узлам: сколько задач, средняя/мин/макс длительность, последняя."""
    out: Dict[str, Any] = {}
    with _lock:
        for t in _state["tasks"].values():
            m = t.get("metrics") or {}
            node = t.get("node_id")
            if not node or "elapsed_ms" not in m:
                continue
            row = out.setdefault(node, {"node_id": node, "tasks": 0, "total_ms": 0,
                                        "min_ms": None, "max_ms": None,
                                        "last_finished": None, "modes": {}})
            ms = int(m.get("elapsed_ms") or 0)
            row["tasks"] += 1
            row["total_ms"] += ms
            row["min_ms"] = ms if row["min_ms"] is None else min(row["min_ms"], ms)
            row["max_ms"] = ms if row["max_ms"] is None else max(row["max_ms"], ms)
            mode = m.get("mode")
            if mode:
                row["modes"][mode] = row["modes"].get(mode, 0) + 1
            if t.get("finished"):
                row["last_finished"] = t["finished"]
    for row in out.values():
        row["avg_ms"] = round(row.pop("total_ms") / row["tasks"], 1)
    return out


def tasks() -> List[Dict[str, Any]]:
    with _lock:
        return list(_state["tasks"].values())


def choose(env: str | None = None, digest: str | None = None,
           max_age_sec: int = 120) -> Optional[Dict[str, Any]]:
    """Выбрать узел: online, свежий heartbeat, подходящий env; больше ядер, меньше running-задач."""
    import datetime as _dt

    now = _dt.datetime.now(_dt.timezone.utc)
    with _lock:
        running: Dict[str, int] = {}
        for t in _state["tasks"].values():
            if t.get("status") == "running" and t.get("node_id"):
                running[t["node_id"]] = running.get(t["node_id"], 0) + 1

        best = None
        best_score = None
        for n in _state["nodes"].values():
            if n.get("status") != "online":
                continue
            try:
                seen = _dt.datetime.fromisoformat(n["last_seen"])
            except Exception:
                continue
            if (now - seen).total_seconds() > max_age_sec:
                continue
            man = n.get("manifest") or {}
            if env and env not in (man.get("env") or []):
                continue
            if digest:
                have = [str(d).replace("sha256:", "") for d in (man.get("artifacts") or [])]
                if str(digest).replace("sha256:", "") not in have:
                    continue
            cores = int(((man.get("cpu") or {}).get("cores")) or 1)
            score = (cores, -running.get(n["node_id"], 0))
            if best_score is None or score > best_score:
                best, best_score = n, score
        return best


def reset() -> None:
    with _lock:
        _state["nodes"] = {}
        _state["tasks"] = {}
        _save()


_load()
