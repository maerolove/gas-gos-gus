from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import classifier

client = TestClient(app)

DATA = {
    "chat": ["привет как дела", "спасибо большое", "как ты сегодня", "доброе утро друг", "что нового у тебя"],
    "document": ["сделай договор на поставку", "нужен акт сверки", "подготовь письмо в банк", "счет фактура за март", "договор аренды помещения"],
    "code": ["исправь ошибку в функции", "напиши тест на питон", "собери проект докер", "почему падает сервер", "отрефактори модуль"],
    "math": ["посчитай интеграл", "реши уравнение", "сколько будет 15 процентов", "производная функции", "матрица определитель"],
    "search": ["найди в интернете", "погугли цены", "какие новости сегодня", "поищи отзывы", "где купить билеты"],
    "action": ["включи свет", "открой дверь", "запусти задачу", "останови процесс", "перезагрузи узел"],
}


@pytest.fixture(autouse=True)
def tmp_root(tmp_path, monkeypatch):
    monkeypatch.setattr(classifier, "ROOT", tmp_path / "clf")
    import business.app as app_mod
    app_mod.CLF = classifier.Tier0()
    return tmp_path


def _train(epochs=4):
    clf = classifier.Tier0()
    rows = [(t, label) for label, texts in DATA.items() for t in texts]
    clf.fit_many(rows, epochs=epochs)
    return clf


def test_accuracy_on_holdout():
    clf = _train()
    probes = [
        ("привет друг как дела", "chat"),
        ("подготовь договор поставки", "document"),
        ("исправь тест в проекте", "code"),
        ("реши уравнение с матрицей", "math"),
        ("найди отзывы в интернете", "search"),
        ("запусти процесс на узле", "action"),
    ]
    ok = sum(1 for text, want in probes if clf.predict(text)["label"] == want)
    assert ok >= 5, [clf.predict(t)["label"] for t, _ in probes]


def test_margin_and_probs():
    clf = _train()
    res = clf.predict("найди в интернете отзывы")
    assert 0.0 <= res["margin"] <= 1.0
    assert res["label"] in DATA
    assert sum(res["probs"].values()) <= 1.01


def test_unknown_label_added():
    clf = _train(epochs=1)
    clf.fit("переведи текст на английский", "translate")
    assert "translate" in clf.labels
    assert clf.predict("переведи текст на английский")["label"] == "translate"


def test_save_and_load(tmp_root):
    clf = _train()
    meta = clf.save()
    assert meta["bytes"] > 0 and len(meta["sha256"]) == 64
    again = classifier.Tier0.load()
    assert again.labels == clf.labels
    assert again.predict("реши уравнение")["label"] == clf.predict("реши уравнение")["label"]


def test_feedback_endpoint(tmp_root):
    r = client.post("/feedback", json={"text": "привет как дела друг", "label": "chat"})
    assert r.status_code == 200 and r.json()["ok"]
    assert (classifier.ROOT / "feedback.jsonl").exists()
    r2 = client.post("/classify", json={"text": "привет друг"})
    assert r2.status_code == 200 and r2.json()["label"] == "chat"
