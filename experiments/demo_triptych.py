"""Сквозное демо GAS/GOS/GUS-триптиха (без GPU, без сети, < 5 с).

Цепочка: манифест узла → артефакт (digest) → поручение (/tasks) → исполнение (/tasks/run)
→ метрики/дело (metrics.digest) → поверхность (/surface/text).

Запуск: python experiments/demo_triptych.py
Выход: artifacts/demo-triptych/report.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from business.app import app  # noqa: E402
from gnu import artifacts, canon, keys, manifest as man_mod, nodes  # noqa: E402

OUT = ROOT / "artifacts" / "demo-triptych"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    c = TestClient(app)
    nodes.reset()

    # 1. Узел: ключ + манифест → регистрация
    priv, pub = keys.new_keypair()
    m = man_mod.build(priv, node_id="node:demo-pc", cpu="x86_64", cores=4,
                      display={"surface": "webapp", "uri": "/webapp", "size_class": "gui", "title": "GAS demo"})
    r = c.post("/nodes/register", json={"manifest": m, "pub": keys.public_b64(pub)})
    assert r.status_code == 200, r.text

    # 2. Авторизация владельца (A2)
    tok = c.post("/auth", json={"idp": "web-key", "subject": "demo", "ttl_s": 600, "level": "owner"}).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}

    # 3. Артефакт: манифест + blob (CAS)
    blob = b"demo-artifact"
    digest = hashlib.sha256(blob).hexdigest()
    am = {
        "v": 1, "id": "gas/demo-task:0.1.0", "kind": "oci", "digest": f"sha256:{digest}", "size": len(blob),
        "entrypoint": [sys.executable, "-c", "print('task-ok: hello from GAS node')"],
        "env": ["oci"], "arch": ["x86_64"], "network": "none", "license": "Apache-2.0", "stage": "стенд",
    }
    am["author"] = keys.public_b64(pub)
    am["author_sig"] = keys.sign(priv, canon.canon({k: v for k, v in am.items() if k != "author_sig"}))
    import base64 as _b64
    r = c.post("/artifacts", json={"manifest": am, "blob_b64": _b64.b64encode(blob).decode()}, headers=H)
    assert r.status_code == 200, r.text[:300]

    # 4. Поручение (задача) на узел
    r = c.post("/tasks", json={
        "kind": "container",
        "payload": json.dumps({"digest": digest, "limits": {"ms": 5000}}),
        "target_node": "node:demo-pc",
    }, headers=H)
    assert r.status_code == 200, r.text[:300]
    task_id = r.json()["id"]

    # 5. Исполнение на узле
    r = c.post("/tasks/run", json={"node_id": "node:demo-pc"}, headers=H)
    assert r.status_code == 200, r.text[:300]
    res = r.json()["result"]
    assert res.get("ok") and res.get("exit_code") == 0, res

    # 6. Дело/метрики: статус done, digest в metrics
    tasks = c.get("/tasks").json()["tasks"]
    done = next(t for t in tasks if t["id"] == task_id)
    assert done["status"] == "done", done
    assert done["metrics"]["digest"] == digest

    # 7. Поверхность: text-рендер содержит задачу; state отвечает
    surf = c.get("/surface/text")
    st = c.get("/surface/state", headers=H)
    assert surf.status_code == 200 and task_id[:8] in surf.text
    assert st.status_code == 200

    report = {
        "node": "node:demo-pc", "task_id": task_id, "status": done["status"],
        "metrics": done["metrics"], "artifact_digest": digest,
        "surface_text_bytes": len(surf.content), "surface_state_code": st.status_code,
        "exit_code": res.get("exit_code"), "stdout": (res.get("stdout") or "")[:120],
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
