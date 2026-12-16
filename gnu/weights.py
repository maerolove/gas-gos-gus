# GRACE-MARKUP: v21.0
# MODULE: weights
# PURPOSE: Роутинг весов: под интент выбирается база + цепочка модулей (адаптеров).
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: typing

"""Роутинг весов: под интент выбирается база + цепочка модулей (адаптеров).

Идея: любая модель (база) может работать в парадигме GOS, если под задачу
подставляется цепочка весов. Модуль описывает, какие интенты он обслуживает.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

DEFAULT_CHAIN: Dict[str, List[str]] = {
    "code": ["code"],
    "devops": ["code", "system"],
    "network": ["system"],
    "system": ["system"],
    "reasoning": ["reasoning", "lang"],
    "security": ["security", "system"],
    "chat": ["lang"],
}


def _score(module: Dict[str, Any], tags: List[str]) -> tuple:
    intents = [str(x) for x in (module.get("intents") or [])]
    hits = len(set(intents) & set(tags))
    installed = 1 if module.get("status") == "installed" else 0
    priority = int(module.get("priority") or 0)
    return (hits, installed, priority)


def route(intent: Optional[str], modules: List[Dict[str, Any]],
          base_model: Optional[str] = None) -> Dict[str, Any]:
    """Вернуть базу и упорядоченную цепочку модулей под интент."""
    tags = DEFAULT_CHAIN.get(str(intent or ""), [])
    candidates = []
    for m in modules:
        if base_model and m.get("base_model") and m["base_model"] != base_model:
            continue
        if m.get("status") == "disabled":
            continue
        sc = _score(m, tags)
        if sc[0] == 0 and tags:
            continue
        candidates.append((sc, m))
    candidates.sort(key=lambda x: x[0], reverse=True)

    chain = [c[1]["id"] for c in candidates]
    bases = [str(m.get("base_model")) for _, m in candidates if m.get("base_model")]
    base = base_model or (bases[0] if bases else None)
    return {
        "intent": intent,
        "base": base,
        "chain": chain,
        "reason": ("no matching modules" if not chain else f"matched by {tags or ['any']}"),
        "modules": [{"id": c[1]["id"], "type": c[1].get("type"),
                     "status": c[1].get("status"), "score": list(c[0])} for c in candidates],
    }
