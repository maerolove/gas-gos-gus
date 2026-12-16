import json
import subprocess
import sys

ROOT = r"C:\Agents\.opencode\agents\gas_mvp"
sys.path.insert(0, ROOT)
from gnu import classifier  # noqa: E402

clf = classifier.Tier0.load()
tests = [
    "контейнер не стартует после деплоя",
    "напиши функцию сортировки на python",
    "диск заполнен на 99 процентов",
    "утечка токена в логах",
    "днс не резолвится",
    "объясни логику решения",
]
ok = 0
for t in tests:
    r = json.loads(subprocess.check_output(["node", r"C:\Agents\.opencode\agents\gas_mvp\core-rs\run_wasi.js", t], text=True, encoding="utf-8"))
    p = clf.predict(t)
    match = (r["label"] == p["label"]) and abs(r["margin"] - p["margin"]) < 0.001
    ok += int(match)
    print(f"{t[:40]:42} py={p['label']:9} {p['margin']:.3f} | rs={r['label']:9} {r['margin']:.3f} | {'OK' if match else 'DIFF'}")
print(f"matched {ok}/{len(tests)}; wasm size = {__import__('os').path.getsize(r'C:\\Agents\\.opencode\\agents\\gas_mvp\\core-rs\\target\\wasm32-wasip1\\release\\core.wasm')} bytes")
