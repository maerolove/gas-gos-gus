"""gasctl — минимальный «1-bit» клиент к узлу GAS (CLI).

Примеры:
  python cli/gasctl.py --base http://127.0.0.1:8120 login
  python cli/gasctl.py classify "контейнер не стартует"
  python cli/gasctl.py task add --kind echo --text "dns не работает"
  python cli/gasctl.py tasks
  python cli/gasctl.py plan --env oci
  python cli/gasctl.py artifacts
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

TOKEN_FILE = Path(os.path.expandvars(r"%USERPROFILE%\.config\gas\token.json"))
CACHE_DIR = Path(os.path.expandvars(r"%USERPROFILE%\.config\gas\state_cache"))


def cache_path(base: str) -> Path:
    safe = base.replace("://", "_").replace("/", "_").replace(":", "_")
    return CACHE_DIR / f"{safe}.json"


def print_state(res: dict, suffix: str = "") -> None:
    v = res.get("viewer", {})
    stale = res.get("stale")
    print(f"\nрабочее место · {v.get('subject_id')} · {v.get('level')} · {res.get('generated_at')}"
          + (" · УСТАРЕЛО" if stale else "") + suffix)
    nodes = res.get("nodes") or []
    print(f"ноды: {len(nodes)}")
    for n in nodes:
        print(f"  {str(n.get('node_id')):24s} {n.get('status'):8s} stale={n.get('stale')}")
    tasks = res.get("tasks") or []
    print(f"задачи: {len(tasks)}")
    for t in tasks[:10]:
        print(f"  {str(t.get('task_id'))[:8]} {str(t.get('status')):8s} "
              f"{str(t.get('intent') or '-'):10s} {t.get('elapsed_ms') or ''}")
BASE_DEFAULT = os.environ.get("GAS_BASE", "http://127.0.0.1:8110")


def call(base: str, path: str, data: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base.rstrip("/") + path,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "ignore")
        try:
            return exc.code, json.loads(body)
        except Exception:
            return exc.code, {"detail": body[:200]}
    except Exception as exc:  # noqa: BLE001
        return 0, {"detail": str(exc)[:200]}


def load_token(base: str) -> str | None:
    if not TOKEN_FILE.exists():
        return None
    try:
        d = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        return d.get(base, {}).get("token")
    except Exception:  # noqa: BLE001
        return None


def save_token(base: str, token: str) -> None:
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    d = {}
    if TOKEN_FILE.exists():
        try:
            d = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            d = {}
    d[base] = {"token": token}
    TOKEN_FILE.write_text(json.dumps(d, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(prog="gasctl")
    ap.add_argument("--base", default=BASE_DEFAULT)
    ap.add_argument("--subject", default=os.environ.get("USERNAME", "user"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("login")
    p_cls = sub.add_parser("classify")
    p_cls.add_argument("text")

    p_task = sub.add_parser("task")
    tsub = p_task.add_subparsers(dest="tcmd", required=True)
    tadd = tsub.add_parser("add")
    tadd.add_argument("--kind", default="echo")
    tadd.add_argument("--payload", default="")
    tadd.add_argument("--text", default=None)

    sub.add_parser("tasks")

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--env", default=None)
    p_plan.add_argument("--digest", default=None)

    sub.add_parser("artifacts")
    p_state = sub.add_parser("state")
    p_state.add_argument("--offline", action="store_true", help="только локальный кэш")
    p_inv = sub.add_parser("invite")
    p_inv.add_argument("--level", default="owner")
    p_inv.add_argument("--ttl", type=int, default=86400)

    p_join = sub.add_parser("join")
    p_join.add_argument("--code", required=True)
    p_join.add_argument("--node-id", default=None)
    p_join.add_argument("--server", default=None, help="куда подключить (по умолчанию --base)")
    p_watch = sub.add_parser("watch")
    p_watch.add_argument("--seconds", type=float, default=0, help="0 = бесконечно")
    p_watch.add_argument("--interval", type=float, default=2.0)
    p_run = sub.add_parser("run")
    p_run.add_argument("digest")
    p_run.add_argument("--node", required=True)

    args = ap.parse_args()
    base = args.base
    token = load_token(base)

    if args.cmd == "login":
        st, res = call(base, "/auth", {"idp": "web-key", "subject": args.subject,
                                       "ttl_s": 86400, "level": "owner"})
        if st != 200:
            print("login failed:", st, res)
            sys.exit(1)
        save_token(base, res["token"])
        print("ok, token saved for", base)
        return

    if args.cmd == "classify":
        st, res = call(base, "/classify", {"text": args.text})
        print(st, json.dumps(res, ensure_ascii=False))
        return

    if args.cmd == "task":
        if not token:
            print("нужен login")
            sys.exit(1)
        body = {"kind": args.kind, "payload": args.payload}
        if args.text:
            body["text"] = args.text
        st, res = call(base, "/tasks", body, token)
        if st != 200:
            print("error", st, res)
            sys.exit(1)
        print(f"{res['id']}  intent={res.get('intent')}  source={res.get('intent_source')}")
        return

    if args.cmd == "tasks":
        st, res = call(base, "/tasks")
        for t in res.get("tasks", []):
            print(f"{t['id'][:8]}  {t['status']:8s} {t['kind']:10s} {t.get('intent') or '-':10s} {t.get('result') or ''}"[:110])
        return

    if args.cmd == "plan":
        body = {}
        if args.env:
            body["env"] = args.env
        if args.digest:
            body["digest"] = args.digest
        st, res = call(base, "/tasks/plan", body)
        print(st, json.dumps(res, ensure_ascii=False))
        return

    if args.cmd == "artifacts":
        st, res = call(base, "/artifacts")
        for a in res.get("artifacts", []):
            print(f"{a['id']:24s} {a['digest'][:16]}  {a.get('size')}  {a.get('license')}")
        return

    if args.cmd == "invite":
        if not token:
            print("нужен login")
            sys.exit(1)
        st, res = call(base, "/invites", {"level": args.level, "ttl_sec": args.ttl}, token)
        if st != 200:
            print("error", st, res)
            sys.exit(1)
        print(f"code: {res['code']}  level: {res['level']}  expires: {res['expires_at']}")
        return

    if args.cmd == "join":
        import os as _os
        sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
        from gnu import keys as _keys, manifest as _man
        target = (args.server or base).rstrip("/")
        priv, pub = _keys.new_keypair()
        m = _man.build(priv, cpu="x86_64", cores=_os.cpu_count() or 1,
                       node_id=args.node_id or f"node:{_os.environ.get('COMPUTERNAME', 'pc').lower()}")
        st, res = call(target, "/join", {"code": args.code, "manifest": m,
                                         "pub": _keys.public_b64(pub)})
        if st != 200:
            print("join failed", st, res)
            sys.exit(1)
        save_token(target, res["token"])
        print(f"joined: {res['node']['node_id']}  level: {res['level']}  -> {target}")
        return

    if args.cmd == "state":
        path = cache_path(base)
        if args.offline:
            if not path.exists():
                print("кэша нет:", path)
                sys.exit(1)
            import json as _json
            res = _json.loads(path.read_text(encoding="utf-8"))
            res["stale"] = True
            print_state(res, suffix=" · из кэша")
            return
        if not token:
            print("нужен login")
            sys.exit(1)
        st, res = call(base, "/surface/state", None, token)
        if st == 200:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
            print_state(res)
            return
        print("сервер недоступен:", st, res.get("detail"))
        if path.exists():
            import json as _json
            cached = _json.loads(path.read_text(encoding="utf-8"))
            cached["stale"] = True
            print_state(cached, suffix=" · из кэша")
            return
        sys.exit(1)

    if args.cmd == "watch":
        import time
        seen = set()
        st, res = call(base, "/tasks")
        for t in res.get("tasks", []):
            seen.add(t["id"])
        print(f"watch: {len(seen)} существующих задач, интервал {args.interval}s")
        deadline = time.time() + args.seconds if args.seconds else None
        try:
            while True:
                st, res = call(base, "/tasks")
                for t in res.get("tasks", []):
                    if t["id"] in seen:
                        continue
                    seen.add(t["id"])
                    print(f"+ {t['id'][:8]} {t['status']:8s} {t['kind']:10s} "
                          f"intent={t.get('intent') or '-'} result={(t.get('result') or '')[:40]}")
                if deadline and time.time() >= deadline:
                    break
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("stopped")
        return

    if args.cmd == "run":
        if not token:
            print("нужен login")
            sys.exit(1)
        st, res = call(base, "/tasks/run", {"node_id": args.node}, token)
        print(st, json.dumps(res, ensure_ascii=False)[:600])
        return


if __name__ == "__main__":
    main()
