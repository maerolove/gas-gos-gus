# GRACE-MARKUP: v21.0
# MODULE: classifier
# PURPOSE: Tier-0 классификатор: хешированные n-граммы + softmax-регрессия, online SGD.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: hashlib, json, re, zlib, pathlib, typing, numpy

"""Tier-0 классификатор: хешированные n-граммы + softmax-регрессия, online SGD.

Цель: 1–3 мс на запрос, 2–5 МБ на диске, обучение на лету без перезапуска.
"""
from __future__ import annotations

import hashlib
import json
import re
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent / "data" / "classifier"
DIM = 1 << 18  # 262144 бакета
WORD_RE = re.compile(r"[a-zа-яё0-9_]+", re.I)


def _tokens(text: str) -> List[str]:
    t = " " + text.lower().replace("ё", "е") + " "
    words = WORD_RE.findall(t)
    feats = list(words)
    feats += [f"{a}_{b}" for a, b in zip(words, words[1:])]
    for w in words:
        w2 = f"<{w}>"
        feats += [w2[i:i + 3] for i in range(len(w2) - 2)]
    return feats


def _bucket(tok: str) -> int:
    return zlib.crc32(tok.encode("utf-8")) % DIM


class Tier0:
    def __init__(self, labels: Optional[List[str]] = None, lr: float = 0.35) -> None:
        self.labels: List[str] = labels or []
        self.lr = lr
        self.W = np.zeros((DIM, len(self.labels)), dtype=np.float32)
        self.seen = 0

    # --- внутреннее ---
    def _ensure(self, label: str) -> int:
        if label not in self.labels:
            self.labels.append(label)
            self.W = np.hstack([self.W, np.zeros((DIM, 1), dtype=np.float32)])
        return self.labels.index(label)

    def _scores(self, feats: List[str]) -> np.ndarray:
        if self.W.shape[1] == 0:
            return np.zeros(0, dtype=np.float32)
        idx = np.fromiter((_bucket(f) for f in feats), dtype=np.int64, count=len(feats))
        if idx.size == 0:
            return np.zeros(self.W.shape[1], dtype=np.float32)
        return self.W[idx].sum(axis=0)

    @staticmethod
    def _softmax(z: np.ndarray) -> np.ndarray:
        z = z - z.max()
        e = np.exp(z)
        return e / (e.sum() + 1e-9)

    # --- API ---
    def predict(self, text: str) -> Dict[str, object]:
        if self.W.shape[1] == 0:
            return {"label": None, "margin": 0.0, "probs": {}}
        feats = _tokens(text)
        p = self._softmax(self._scores(feats))
        order = np.argsort(p)[::-1]
        top, second = order[0], order[1] if len(order) > 1 else order[0]
        return {
            "label": self.labels[top],
            "margin": float(p[top] - p[second]),
            "probs": {self.labels[i]: round(float(p[i]), 4) for i in order[:3]},
        }

    def fit(self, text: str, label: str) -> None:
        feats = _tokens(text)
        if not feats:
            return
        ci = self._ensure(label)
        p = self._softmax(self._scores(feats))
        grad = p.copy()
        grad[ci] -= 1.0
        grad *= self.lr
        idx = np.fromiter((_bucket(f) for f in feats), dtype=np.int64, count=len(feats))
        np.add.at(self.W, idx, -grad[None, :])
        self.seen += 1

    def fit_many(self, rows: List[Tuple[str, str]], epochs: int = 3) -> int:
        for _ in range(epochs):
            for text, label in rows:
                self.fit(text, label)
        return self.seen

    # --- персистентность ---
    def save(self, root: Optional[Path] = None) -> Dict[str, object]:
        base = Path(root) if root else ROOT
        base.mkdir(parents=True, exist_ok=True)
        nz = np.nonzero(self.W)
        data = {
            "labels": self.labels,
            "seen": self.seen,
            "lr": self.lr,
            "idx": nz[0].astype(np.int32),
            "col": nz[1].astype(np.int16),
            "val": self.W[nz].astype(np.float32),
        }
        path = base / "weights.npz"
        np.savez_compressed(path, **data)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (base / "meta.json").write_text(json.dumps(
            {"labels": self.labels, "seen": self.seen, "sha256": digest,
             "bytes": path.stat().st_size}, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"sha256": digest, "bytes": path.stat().st_size, "seen": self.seen}

    @classmethod
    def load(cls, root: Optional[Path] = None) -> "Tier0":
        base = Path(root) if root else ROOT
        path = base / "weights.npz"
        if not path.exists():
            return cls()
        z = np.load(path)
        obj = cls(labels=[str(x) for x in z["labels"]], lr=float(z["lr"]))
        obj.seen = int(z["seen"])
        obj.W = np.zeros((DIM, max(1, len(obj.labels))), dtype=np.float32)
        obj.W[z["idx"], z["col"]] = z["val"]
        return obj
