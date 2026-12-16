# GRACE-MARKUP: v21.0
# MODULE: surface
# PURPOSE: Поверхности (surfaces): одно состояние — разные отображения.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: datetime, html, typing, uuid

"""Поверхности (surfaces): одно состояние — разные отображения.

Идея автора: проникновение из любой среды в любую, отображение хоть в консоли,
хоть в браузере, хоть одним битом, хоть графически. Здесь — минимальный слой,
который доказывает принцип: одно ядро, разные рендереры.
"""
from __future__ import annotations

import datetime as dt
import html
from typing import Any, Dict, List

MODES = ("text", "html", "bits", "json")


def _rows(tasks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for t in tasks:
        out.append({
            "id": str(t.get("id", ""))[:8],
            "status": t.get("status", "?"),
            "kind": t.get("kind", "?"),
            "intent": t.get("intent") or "-",
            "node": t.get("node_id") or "-",
        })
    return out


def render_text(tasks: List[Dict[str, Any]]) -> str:
    lines = ["ID       STATUS   KIND       INTENT     NODE"]
    for r in _rows(tasks):
        lines.append(f"{r['id']:8s} {r['status']:8s} {r['kind']:10s} {r['intent']:10s} {r['node']}")
    return "\n".join(lines)


def render_html(tasks: List[Dict[str, Any]]) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(r['id'])}</td><td>{html.escape(r['status'])}</td>"
        f"<td>{html.escape(r['kind'])}</td><td>{html.escape(r['intent'])}</td>"
        f"<td>{html.escape(r['node'])}</td></tr>"
        for r in _rows(tasks))
    return ("<!doctype html><html lang='ru'><meta charset='utf-8'>"
            "<body style='font:13px system-ui;background:#111;color:#eee'>"
            "<h2>GAS · задачи</h2><table border='1' cellpadding='4' "
            "style='border-collapse:collapse'>"
            "<tr><th>ID</th><th>Status</th><th>Kind</th><th>Intent</th><th>Node</th></tr>"
            f"{rows}</table></body></html>")


def render_bits(tasks: List[Dict[str, Any]]) -> str:
    """Один бит на задачу: 1 — завершена, 0 — в работе/очереди."""
    return "".join("1" if t.get("status") == "done" else "0" for t in tasks)


def build_state(subject: str, level: str, lvl: int, nodes: List[Dict[str, Any]],
                tasks: List[Dict[str, Any]], metrics: Dict[str, Any],
                catalog: List[Dict[str, Any]] | None = None,
                stale_after_s: int = 30) -> Dict[str, Any]:
    """Авторизованный снимок по контракту Astra (schema 1.0)."""
    import uuid

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    own = [t for t in tasks if lvl >= 3 or t.get("subject") == subject]
    node_ids = {t.get("node_id") for t in own if t.get("node_id")}
    visible_nodes = [n for n in nodes
                     if lvl >= 3 or n.get("node_id") in node_ids or n.get("subject") == subject]

    def _age(ts: str | None) -> float | None:
        try:
            return (now - dt.datetime.fromisoformat(ts)).total_seconds()
        except Exception:  # noqa: BLE001
            return None

    node_rows = []
    for n in visible_nodes:
        age = _age(n.get("last_seen"))
        node_rows.append({
            "node_id": n.get("node_id"),
            "name": n.get("node_id"),
            "status": n.get("status") if n.get("status") == "online" else "unknown",
            "last_seen_at": n.get("last_seen"),
            "stale": True if age is None else age > stale_after_s,
            "running_count": sum(1 for t in own if t.get("node_id") == n.get("node_id")
                                 and t.get("status") == "running"),
            "metrics": metrics.get(n.get("node_id")),
        })

    task_rows = []
    for t in own:
        m = t.get("metrics") or {}
        task_rows.append({
            "task_id": t.get("id"),
            "node_id": t.get("node_id"),
            "intent": t.get("intent"),
            "status": t.get("status"),
            "updated_at": t.get("finished") or t.get("claimed") or t.get("created"),
            "elapsed_ms": m.get("elapsed_ms"),
            "is_mine": t.get("subject") == subject,
            "stale": False,
        })

    return {
        "schema_version": "1.0",
        "snapshot_id": uuid.uuid4().hex,
        "generated_at": now.isoformat(),
        "data_as_of": now.isoformat(),
        "stale_after_s": stale_after_s,
        "stale": False,
        "partial": False,
        "viewer": {"subject_id": subject or None, "level": level,
                   "scope_id": None, "expires_at": None},
        "nodes": node_rows,
        "tasks": task_rows,
        "catalog": catalog or [],
    }


def render(tasks: List[Dict[str, Any]], mode: str) -> Any:
    if mode == "text":
        return render_text(tasks)
    if mode == "html":
        return render_html(tasks)
    if mode == "bits":
        return render_bits(tasks)
    if mode == "json":
        return _rows(tasks)
    raise ValueError(f"unknown mode: {mode}")
