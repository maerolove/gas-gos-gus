"""Бенч Tier-0 классификатора (CPU, NumPy): синтетический датасет 6 классов, train/test, метрики.

Запуск: python experiments/classifier_bench.py
Выход: artifacts/classifier-bench/metrics.json
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gnu.classifier import Tier0  # noqa: E402

OUT = ROOT / "artifacts" / "classifier-bench"
OUT.mkdir(parents=True, exist_ok=True)

random.seed(42)
np.random.seed(42)

TEMPLATES = {
    "devops": ["{svc} не стартует", "{svc} падает после деплоя", "деплой {svc} не проходит", "контейнер {svc} упал", "ci пайплайн {svc} красный", "nginx 502 на {svc}"],
    "network": ["{host} не пингуется", "днс {host} не резолвится", "vpn {host} не подключается", "таймаут соединения с {host}", "порт {host} закрыт", "нет доступа к {host}"],
    "code": ["напиши функцию для {what}", "исправь баг в {what}", "отрефактори {what}", "добавь тест на {what}", "почему падает {what}", "оптимизируй {what}"],
    "system": ["диск {what} заполнен", "память кончается на {what}", "процесс {what} жрет cpu", "очередь {what} встала", "лог {what} растет", "система тормозит из-за {what}"],
    "reasoning": ["объясни логику {what}", "сравни два подхода {what}", "докажи утверждение про {what}", "разбери ошибку в {what}", "какой вариант {what} лучше", "почему это работает в {what}"],
    "security": ["утечка токена в {what}", "подозрительный логин в {what}", "нужна ротация ключей {what}", "ктото получил доступ к {what}", "аудит прав {what}", "закрой уязвимость в {what}"],
}
SLOTS = {
    "devops": ["сервис", "pod", "api", "worker", "scheduler", "frontend"],
    "network": ["хост", "шлюз", "роутер", "сервер", "адрес", "узел"],
    "code": ["модуль", "скрипт", "класс", "функцию", "парсер", "отчет"],
    "system": ["диск", "память", "процесс", "очередь", "лог", "сервис"],
    "reasoning": ["решения", "алгоритма", "задачи", "системы", "подхода", "вывода"],
    "security": ["логах", "системе", "сервисе", "узле", "аккаунте", "хранилище"],
}


def gen(n_per_class: int = 200) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Train — первые 4 шаблона класса; test — 2 отложенных шаблона (проверка обобщения)."""
    train: list[tuple[str, str]] = []
    test: list[tuple[str, str]] = []
    for label, temps in TEMPLATES.items():
        for i in range(n_per_class):
            s = random.choice(SLOTS[label])
            t_tr = temps[i % 4]
            t_te = temps[4 + (i % 2)]
            train.append((t_tr.format(svc=s, host=s, what=s), label))
            test.append((t_te.format(svc=s, host=s, what=s), label))
    random.shuffle(train)
    random.shuffle(test)
    return train, test


def main() -> None:
    train, test = gen()
    t0 = time.time()
    clf = Tier0()
    clf.fit_many(train, epochs=5)
    train_s = time.time() - t0
    t1 = time.time()
    ok, lat = 0, []
    for text, label in test:
        st = time.time()
        pred = clf.predict(text)
        lat.append((time.time() - st) * 1000)
        ok += int(pred["label"] == label)
    test_s = time.time() - t1
    metrics = {
        "dataset": len(train) + len(test), "train": len(train), "test": len(test),
        "classes": len(TEMPLATES), "epochs": 5,
        "accuracy": round(ok / len(test), 4),
        "train_s": round(train_s, 2), "test_s": round(test_s, 2),
        "p50_ms": round(float(np.percentile(lat, 50)), 3),
        "p95_ms": round(float(np.percentile(lat, 95)), 3),
    }
    (OUT / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False))
    assert metrics["accuracy"] >= 0.75, f"accuracy too low: {metrics['accuracy']}"


if __name__ == "__main__":
    main()
