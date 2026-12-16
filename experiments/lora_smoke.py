"""Tiny LoRA smoke-test (чистый NumPy, CPU, < 5 с): адаптер низкого ранга поверх замороженной W0.

Задача: y = x @ W_true^T; базовая W0 случайна; обучаем только LoRA-факторы A, B (rank=2).
Выход: artifacts/lora-smoke/{adapter.json, metrics.json, train.log}
Запуск: python experiments/lora_smoke.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "artifacts" / "lora-smoke"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    t0 = time.time()
    rng = np.random.default_rng(1234)
    n_in, n_out, rank = 16, 8, 2
    W0 = rng.normal(0, 0.3, (n_out, n_in))          # замороженная база
    W_true = rng.normal(0, 1.0, (n_out, n_in))      # целевое отображение
    X = rng.normal(0, 1, (512, n_in))
    Y = X @ W_true.T

    A = rng.normal(0, 0.01, (rank, n_in))
    B = np.zeros((n_out, rank))
    lr = 0.05
    base_loss = float(((X @ W0.T - Y) ** 2).mean())
    log_lines = [f"base_loss (W0 only) = {base_loss:.6f}"]

    loss = base_loss
    for step in range(400):
        W = W0 + B @ A
        err = X @ W.T - Y
        loss = float((err ** 2).mean())
        gW = (2.0 / len(X)) * err.T @ X
        B -= lr * (gW @ A.T)
        A -= lr * (B.T @ gW)
        if step % 100 == 0 or step == 399:
            log_lines.append(f"step {step:3d} loss {loss:.6f}")
    elapsed = time.time() - t0
    adapter = {"rank": rank, "A": A.tolist(), "B": B.tolist(),
               "base_sha": "numpy-seed-1234", "in_dim": n_in, "out_dim": n_out}
    metrics = {"base_loss": base_loss, "final_loss": loss,
               "reduction_pct": round(100.0 * (1 - loss / base_loss), 2),
               "steps": 400, "elapsed_s": round(elapsed, 3),
               "params_lora": int(A.size + B.size), "params_base": int(W0.size)}
    (OUT / "adapter.json").write_text(json.dumps(adapter), encoding="utf-8")
    (OUT / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "train.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False))
    assert metrics["reduction_pct"] > 50.0, "LoRA должна заметно снижать loss"


if __name__ == "__main__":
    main()
