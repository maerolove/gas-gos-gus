from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from business.app import app
from gnu import classifier, router

client = TestClient(app)

DATA = {
    "chat": ["привет как дела", "спасибо большое", "как ты сегодня", "доброе утро друг", "что нового у тебя"],
    "code": ["исправь ошибку в функции", "напиши тест на питон", "собери проект докер", "почему падает сервер", "отрефактори модуль"],
    "math": ["посчитай интеграл", "реши уравнение", "сколько будет 15 процентов", "производная функции", "матрица определитель"],
}


@pytest.fixture(autouse=True)
def tmp_root(tmp_path, monkeypatch):
    monkeypatch.setattr(classifier, "ROOT", tmp_path / "clf")
    import business.app as app_mod
    app_mod.CLF = classifier.Tier0()
    return tmp_path


def _trained(epochs=6):
    clf = classifier.Tier0()
    clf.fit_many([(t, l) for l, ts in DATA.items() for t in ts], epochs=epochs)
    return clf


def test_confident_goes_tier0():
    clf = _trained()
    res = router.route("исправь ошибку в функции", clf, fallback=lambda t: pytest.fail("tier1 вызван"))
    assert res["source"] == "tier0" and res["needs_tier1"] is False
    assert res["label"] == "code"


def test_unsure_falls_back():
    clf = classifier.Tier0()  # без обучения — уверенности нет
    called = {}

    def fb(text):
        called["text"] = text
        return {"label": "math"}

    res = router.route("матрица", clf, fallback=fb)
    assert res["source"] == "tier1" and res["label"] == "math"
    assert called["text"] == "матрица"


def test_tier1_unavailable():
    clf = classifier.Tier0()
    res = router.route("что-то непонятное", clf, fallback=lambda t: None)
    assert res["needs_tier1"] is True and res.get("tier1_unavailable") is True


def test_route_endpoint(tmp_root):
    clf = _trained()
    import business.app as app_mod
    app_mod.CLF = clf
    r = client.post("/route", json={"text": "реши уравнение"})
    assert r.status_code == 200
    body = r.json()
    assert body["label"] == "math" and body["source"] == "tier0"
