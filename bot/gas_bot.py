"""GAS bot: запуск ноды и рабочее место из Telegram (long polling, без зависимостей).

Требуется: GAS_BOT_TOKEN, GAS_API (по умолчанию http://127.0.0.1:8110).
Запуск: python bot/gas_bot.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gnu import keys, manifest  # noqa: E402

TOKEN = os.environ.get("GAS_BOT_TOKEN", "")
API = os.environ.get("GAS_API", "http://127.0.0.1:8110").rstrip("/")
STATE_DIR = Path(os.path.expandvars(r"%USERPROFILE%\.config\gas\bot"))
KEY_FILE = STATE_DIR / "node_key.txt"


def tg(method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read())


def api(path: str, data: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(API + path,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers=h, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, {"detail": exc.read().decode("utf-8", "ignore")[:200]}
    except Exception as exc:  # noqa: BLE001
        return 0, {"detail": str(exc)[:200]}


def node_identity():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_FILE.exists():
        return keys.load_private(KEY_FILE.read_text().strip())
    priv, _ = keys.new_keypair()
    KEY_FILE.write_text(keys.private_b64(priv), encoding="utf-8")
    return priv


def tg_subject(chat_id: int) -> str:
    return f"tg:{chat_id}"


def ensure_node(chat_id: int) -> tuple[str, str]:
    """Регистрирует ноду за субъектом tg:<id>, возвращает (node_id, token)."""
    priv = node_identity()
    pub = keys.public_b64(priv.public_key())
    subj = tg_subject(chat_id)
    st, res = api("/auth", {"idp": "telegram", "subject": subj, "ttl_s": 86400, "level": "owner"})
    if st != 200:
        raise RuntimeError(f"auth failed: {st} {res}")
    token = res["token"]
    node_id = f"node:tg-{chat_id}"
    m = manifest.build(priv, cpu="x86_64", cores=os.cpu_count() or 1, node_id=node_id,
                       display={"surface": "webapp", "uri": f"{API}/webapp",
                                "size_class": "gui", "title": "GAS · моё место"})
    api("/nodes/register", {"manifest": m, "pub": pub}, token)
    return node_id, token


def screen(node_id: str, token: str) -> str:
    st, res = api("/surface/state", None, token)
    if st != 200:
        return f"не удалось получить состояние: {st}"
    v = res.get("viewer", {})
    nodes = res.get("nodes") or []
    tasks = res.get("tasks") or []
    lines = [f"GAS · {v.get('subject_id')} · {v.get('level')}",
             f"нод: {len(nodes)} · задач: {len(tasks)}", ""]
    for n in nodes[:5]:
        lines.append(f"• {n['node_id']} — {n['status']}")
    if not nodes:
        lines.append("• пока нет нод")
    return "\n".join(lines)


def keyboard(node_id: str, token: str) -> dict:
    url = f"{API}/webapp?t={urllib.parse.quote(token)}&node={urllib.parse.quote(node_id)}"
    return {"inline_keyboard": [[{"text": "Открыть рабочее место", "web_app": {"url": url}}]]}


def handle_update(u: dict) -> None:
    msg = u.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()
    if not chat or not text:
        return

    cmd = text.split()[0].lower()
    try:
        node_id, token = ensure_node(chat)
    except Exception as exc:  # noqa: BLE001
        tg("sendMessage", {"chat_id": chat, "text": f"ошибка подключения: {exc}"[:300]})
        return

    if cmd in ("/start", "/auth"):
        tg("sendMessage", {"chat_id": chat, "text": screen(node_id, token),
                           "reply_markup": keyboard(node_id, token)})
    elif cmd == "/whoami":
        tg("sendMessage", {"chat_id": chat,
                           "text": f"субъект: {tg_subject(chat)} · уровень: owner\nнода: {node_id}"})
    elif cmd == "/stand":
        st, res = api("/nodes")
        nodes = res.get("nodes", []) if st == 200 else []
        online = sum(1 for n in nodes if n.get("status") == "online")
        tg("sendMessage", {"chat_id": chat,
                           "text": f"стенд: онлайн {online} из {len(nodes)}",
                           "reply_markup": keyboard(node_id, token)})
    else:
        tg("sendMessage", {"chat_id": chat,
                           "text": "команды: /start /auth /whoami /stand"})


def main() -> None:
    if not TOKEN:
        print("нет GAS_BOT_TOKEN")
        sys.exit(2)
    offset = 0
    print("bot started ->", API)
    while True:
        try:
            data = tg("getUpdates", {"offset": offset, "timeout": 25})
            for u in data.get("result", []):
                offset = u["update_id"] + 1
                handle_update(u)
        except Exception as exc:  # noqa: BLE001
            print("poll error:", str(exc)[:150])
            time.sleep(3)


if __name__ == "__main__":
    main()
