"""Сравнение ранга LoRA на игрушечной задаче (NumPy, CPU).

Ранги 1, 2, 4, 8; одинаковый seed, 400 шагов; выводит loss до/после и число параметров.
Выход: artifacts/lora-ranks/metrics.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "artifacts" / "lora-ranks"
OUT.mkdir(parents=True, exist_ok=True)


def run(rank: int, steps: int = 400, lr: float = 0.05) -> dict:
    rng = np.random.default_rng(1234)
    n_in, n_out = 16, 8
    W0 = rng.normal(0, 0.3, (n_out, n_in))
    W_true = rng.normal(0, 1.0, (n_out, n_in))
    X = rng.normal(0, 1, (512, n_in))
    Y = X @ W_true.T
    A = rng.normal(0, 0.01, (rank, n_in))
    B = np.zeros((n_out, rank))
    base = float(((X @ W0.T - Y) ** 2).mean())
    loss = base
    for _ in range(steps):
        W = W0 + B @ A
        err = X @ W.T - Y
        loss = float((err ** 2).mean())
        gW = (2.0 / len(X)) * err.T @ X
        B -= lr * (gW @ A.T)
        A -= lr * (B.T @ gW)
    return {"rank": rank, "base_loss": round(base, 4), "final_loss": round(loss, 4),
            "reduction_pct": round(100 * (1 - loss / base), 2), "lora_params": int(A.size + B.size)}


def main() -> None:
    res = [run(r) for r in (1, 2, 4, 8)]
    (OUT / "metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
