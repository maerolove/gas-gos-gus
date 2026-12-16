"""«Запустить»: одна команда делает устройство нодой и показывает рабочее место.

Примеры:
  python start_node.py --server http://127.0.0.1:8120 --code <invite>
  python start_node.py --server https://gas.example --login owner
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from gnu import keys, manifest  # noqa: E402

TOKEN_FILE = Path(os.path.expandvars(r"%USERPROFILE%\.config\gas\token.json"))
KEY_FILE = Path(os.path.expandvars(r"%USERPROFILE%\.config\gas\node_key.txt"))


def call(base: str, path: str, data: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base.rstrip("/") + path,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers=h, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "ignore")
        return exc.code, {"detail": body[:200]}
    except Exception as exc:  # noqa: BLE001
        return 0, {"detail": str(exc)[:200]}


def node_keys():
    if KEY_FILE.exists():
        return keys.load_private(KEY_FILE.read_text().strip())
    priv, _ = keys.new_keypair()
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_text(keys.private_b64(priv), encoding="utf-8")
    return priv


def save_token(base: str, token: str) -> None:
    data = {}
    if TOKEN_FILE.exists():
        try:
            data = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
    data[base] = {"token": token}
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def show_state(base: str, token: str) -> None:
    st, res = call(base, "/surface/state", None, token)
    if st != 200:
        print("state:", st, res)
        return
    v = res.get("viewer", {})
    print(f"\nрабочее место · {v.get('subject_id')} · {v.get('level')} · {res.get('generated_at')}")
    nodes = res.get("nodes") or []
    print(f"ноды: {len(nodes)}")
    for n in nodes:
        print(f"  {n['node_id']:24s} {n['status']:8s} stale={n['stale']}")
    tasks = res.get("tasks") or []
    print(f"задачи: {len(tasks)}")
    for t in tasks[:10]:
        print(f"  {t['task_id'][:8]} {t['status']:8s} {t.get('intent') or '-':10s} {t.get('elapsed_ms') or ''}")


def main() -> None:
    ap = argparse.ArgumentParser(prog="start_node")
    ap.add_argument("--server", default=os.environ.get("GAS_SERVER", "http://127.0.0.1:8110"))
    ap.add_argument("--code", default=None, help="код приглашения")
    ap.add_argument("--login", default=None, help="войти как субъект (owner)")
    ap.add_argument("--node-id", default=None)
    args = ap.parse_args()

    base = args.server.rstrip("/")
    priv = node_keys()
    pub = keys.public_b64(priv.public_key())
    node_id = args.node_id or f"node:{socket.gethostname().lower()}"

    if args.code:
        m = manifest.build(priv, cpu="x86_64", cores=os.cpu_count() or 1, node_id=node_id)
        st, res = call(base, "/join", {"code": args.code, "manifest": m, "pub": pub})
        if st != 200:
            print("не удалось подключиться:", st, res)
            sys.exit(1)
        save_token(base, res["token"])
        print(f"готово: {res['node']['node_id']} · уровень {res['level']} · {base}")
        show_state(base, res["token"])
        return

    if args.login:
        st, res = call(base, "/auth", {"idp": "web-key", "subject": args.login,
                                       "ttl_s": 86400, "level": "owner"})
        if st != 200:
            print("логин не удался:", st, res)
            sys.exit(1)
        save_token(base, res["token"])
        m = manifest.build(priv, cpu="x86_64", cores=os.cpu_count() or 1, node_id=node_id)
        st2, res2 = call(base, "/nodes/register", {"manifest": m, "pub": pub}, res["token"])
        print(f"готово: {node_id} · зарегистрирован={st2 == 200} · {base}")
        show_state(base, res["token"])
        return

    print("нужен --code (приглашение) или --login (свой субъект)")


if __name__ == "__main__":
    main()
