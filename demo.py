"""Демо GAS/GOS: один узел — манифест, интент, задача, поверхности.

Запуск:  python demo.py
Зависимости: pip install -r requirements.txt
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from business.app import app


def main() -> None:
    c = TestClient(app)
    print("== GAS / GOS demo ==")

    health = c.get("/health").json()
    print("health:", health.get("status"), "| trust:", health.get("trust"))

    m = c.get("/manifest").json()
    print("node:", m.get("node_id"), "| cpu:", (m.get("cpu") or {}).get("arch"))

    # 1. Классификация интента (Tier-0, без генерации)
    for text in ("контейнер не стартует после деплоя", "днс не резолвится", "утечка токена в логах"):
        r = c.post("/classify", json={"text": text}).json()
        print(f"classify [{text[:32]:32}] -> {r.get('label')} margin={r.get('margin'):.3f}")

    # 2. Авторизация A0–A4
    tok = c.post("/auth", json={"idp": "web-key", "subject": "demo", "ttl_s": 600, "level": "owner"}).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}
    print("auth: ok (level owner)")

    # 3. Задача (поручение)
    t = c.post("/tasks", json={"kind": "echo", "payload": "hello", "text": "днс не резолвится"}, headers=H).json()
    print("task:", t.get("id"), "| kind:", t.get("kind"), "| intent:", t.get("intent"), "| status:", t.get("status"))

    # 4. Поверхности: одна суть — разные рендеры
    st = c.get("/surface/state", headers=H)
    tx = c.get("/surface/text")
    print("surface/state:", st.status_code, "| surface/text:", tx.status_code, "| bytes:", len(tx.content))

    # 5. Метаданные узла
    print("nodes:", len(c.get("/nodes").json().get("nodes", [])), "| tasks:", len(c.get("/tasks").json().get("tasks", [])))
    print("ok")


if __name__ == "__main__":
    main()
