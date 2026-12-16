# GRACE-MARKUP: v21.0
# MODULE: router
# PURPOSE: Роутер Tier-0 → Tier-1 (Decis BERT).
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: json, os, urllib, typing

"""Роутер Tier-0 → Tier-1 (Decis BERT).

Tier-0 быстрый (0.04 мс). Если он не уверен (margin < threshold), запрос уходит
в Tier-1. Tier-1 — внешний HTTP-вызов, поэтому здесь он подключается функцией,
а не жёстко: в тестах и на ПК без Decis роутер просто помечает needs_tier1.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Callable, Dict, Optional

DEFAULT_THRESHOLD = 0.5
DECIS_URL = os.environ.get("GAS_DECIS_URL", "http://127.0.0.1:7860")
DECIS_MODE = os.environ.get("GAS_DECIS_MODE", "centroids_gos_routing")


def decis_classify(text: str, url: Optional[str] = None, timeout: float = 3.0,
                   mode: Optional[str] = None, criteria: Optional[Dict[str, str]] = None) -> Optional[Dict[str, object]]:
    """Спросить Decis (POST /api/decide). Возвращает dict или None при недоступности."""
    base = (url or os.environ.get("GAS_DECIS_URL", DECIS_URL)).rstrip("/")
    body = {"text": text, "mode": mode if mode is not None else os.environ.get("GAS_DECIS_MODE", DECIS_MODE),
            "criteria": criteria or {}}
    req = urllib.request.Request(base + "/api/decide", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    label = data.get("label")
    if not label:
        return None
    return {"label": str(label), "probs": data.get("scores") or {},
            "latency_ms": data.get("latency_ms")}


def route(text: str, tier0, threshold: float = DEFAULT_THRESHOLD,
          fallback: Optional[Callable[[str], Optional[Dict[str, object]]]] = None,
          dec_url: Optional[str] = None) -> Dict[str, object]:
    """Быстрый путь, иначе — Tier-1. fallback по умолчанию — Decis по HTTP."""
    fast = tier0.predict(text)
    margin = float(fast.get("margin") or 0.0)
    label = fast.get("label")

    if label is not None and margin >= threshold:
        return {"label": label, "source": "tier0", "margin": margin,
                "needs_tier1": False}

    fb = fallback if fallback is not None else (lambda t: decis_classify(t, dec_url))
    slow = fb(text)
    if slow and slow.get("label"):
        return {"label": slow["label"], "source": "tier1", "margin": margin,
                "needs_tier1": True, "probs": slow.get("probs", {})}

    return {"label": label, "source": "tier0", "margin": margin,
            "needs_tier1": True, "tier1_unavailable": True}
