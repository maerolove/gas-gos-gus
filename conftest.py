"""Тестовый профиль GAS (T1/T2).

Живые .env и data/ не изменяются:
- выдача токенов POST /auth включается только на время теста через GAS_AUTH_ISSUE=1;
- локальное исполнение runner по умолчанию запрещено: GAS_RUNNER_ALLOW_LOCAL снят,
  тесты явного локального профиля выставляют его сами через monkeypatch;
- изменяемые файлы узлов и статус-листа перенаправляются во временный каталог.
"""
from __future__ import annotations

import pytest

from gnu import nodes, status_store


@pytest.fixture(autouse=True)
def gas_test_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("GAS_AUTH_ISSUE", "1")
    monkeypatch.delenv("GAS_RUNNER_ALLOW_LOCAL", raising=False)
    monkeypatch.setattr(nodes, "FILE", tmp_path / "nodes.json")
    monkeypatch.setattr(status_store, "ROOT", tmp_path / "status_store")
    nodes.reset()
    yield
