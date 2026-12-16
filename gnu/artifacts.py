# GRACE-MARKUP: v21.0
# MODULE: artifacts
# PURPOSE: Контейнер-артефакт: content-addressed хранение манифестов и блобов.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: base64, json, shutil, pathlib, typing, , urllib

"""Контейнер-артефакт: content-addressed хранение манифестов и блобов."""
from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from .canon import canon, sha256
from .keys import load_public, verify_sig

ROOT = Path(__file__).resolve().parent.parent / "data" / "artifacts"

REQUIRED = ["id", "kind", "digest", "size", "entrypoint", "license"]
ALLOWED_LICENSES = {"Apache-2.0", "MIT", "BSD-3-Clause", "CC-BY-4.0"}


class ArtifactError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _dirs(root: Optional[Path] = None) -> tuple[Path, Path]:
    base = Path(root) if root else ROOT
    blobs = base / "blobs" / "sha256"
    mans = base / "manifests"
    blobs.mkdir(parents=True, exist_ok=True)
    mans.mkdir(parents=True, exist_ok=True)
    return blobs, mans


def license_allowed(spdx: str, contour: str = "pilot") -> bool:
    if spdx in ALLOWED_LICENSES:
        return True
    if contour == "personal":
        return True
    return False


def save(manifest: Dict[str, Any], blob: bytes, root: Optional[Path] = None,
         contour: str = "pilot", require_signature: bool = False) -> Dict[str, Any]:
    for k in REQUIRED:
        if not manifest.get(k):
            raise ArtifactError("bad_manifest", f"missing {k}")

    if not license_allowed(manifest["license"], contour):
        raise ArtifactError("license_denied", manifest["license"])

    digest = sha256(blob)
    claimed = str(manifest["digest"]).replace("sha256:", "")
    if digest != claimed:
        raise ArtifactError("artifact_digest_mismatch", f"{digest} != {claimed}")

    sig = manifest.get("author_sig")
    if sig:
        body = {k: v for k, v in manifest.items() if k != "author_sig"}
        pub_b64 = manifest.get("author", "")
        try:
            pub = load_public(pub_b64)
        except Exception as exc:  # noqa: BLE001
            raise ArtifactError("artifact_unsigned", str(exc)[:80]) from exc
        if not verify_sig(pub, sig, canon(body)):
            raise ArtifactError("artifact_unsigned", "bad signature")
    elif require_signature:
        raise ArtifactError("artifact_unsigned", "author_sig required")

    blobs, mans = _dirs(root)
    (blobs / digest).write_bytes(blob)
    stored = dict(manifest)
    stored["size"] = len(blob)
    (mans / f"{digest}.json").write_text(
        json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8")
    return stored


def get(digest: str, root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    _, mans = _dirs(root)
    d = str(digest).replace("sha256:", "")
    p = mans / f"{d}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def blob_path(digest: str, root: Optional[Path] = None) -> Path:
    blobs, _ = _dirs(root)
    return blobs / str(digest).replace("sha256:", "")


def list_all(root: Optional[Path] = None) -> List[Dict[str, Any]]:
    _, mans = _dirs(root)
    out = []
    for p in sorted(mans.glob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            continue
    return out


def unpin(digest: str, root: Optional[Path] = None) -> bool:
    blobs, mans = _dirs(root)
    d = str(digest).replace("sha256:", "")
    mp = mans / f"{d}.json"
    bp = blobs / d
    ok = False
    for p in (mp, bp):
        if p.exists():
            p.unlink()
            ok = True
    return ok


def replicate(digest: str, target_dir: str, root: Optional[Path] = None) -> Dict[str, Any]:
    man = get(digest, root)
    if not man:
        raise ArtifactError("artifact_missing", str(digest))
    src = blob_path(digest, root)
    if not src.exists():
        raise ArtifactError("artifact_missing", str(digest))

    tgt = Path(target_dir)
    tb = tgt / "blobs" / "sha256"
    tm = tgt / "manifests"
    tb.mkdir(parents=True, exist_ok=True)
    tm.mkdir(parents=True, exist_ok=True)

    data = src.read_bytes()
    d = sha256(data)
    if d != str(digest).replace("sha256:", ""):
        raise ArtifactError("artifact_digest_mismatch", d)

    shutil.copy2(src, tb / d)
    (tm / f"{d}.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"digest": d, "replicated_to": str(tgt), "bytes": len(data)}


def from_b64(blob_b64: str) -> bytes:
    return base64.b64decode(blob_b64)


def push_remote(digest: str, base_url: str, token: str, root: Optional[Path] = None) -> Dict[str, Any]:
    """Отправить артефакт на удалённый узел (POST /artifacts с подписанным манифестом)."""
    import urllib.error
    import urllib.request

    man = get(digest, root)
    if not man:
        raise ArtifactError("artifact_missing", str(digest))
    bp = blob_path(digest, root)
    if not bp.exists():
        raise ArtifactError("artifact_missing", str(digest))

    body = json.dumps({
        "manifest": man,
        "blob_b64": base64.b64encode(bp.read_bytes()).decode(),
    }).encode()
    req = urllib.request.Request(
        base_url.rstrip("/") + "/artifacts", data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return {"ok": True, "status": resp.status, "detail": json.loads(resp.read())}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "detail": exc.read().decode("utf-8", "ignore")[:200]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": 0, "detail": str(exc)[:200]}
