# GRACE-MARKUP: v21.0
# MODULE: app
# PURPOSE: Бизнес-сервис MVP: OCR, выжимка, документы, «дело».
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: base64, json, os, pathlib, fastapi, pydantic, business, gnu

"""Бизнес-сервис MVP: OCR, выжимка, документы, «дело».

Всё локально. Платные API не вызываются. Данные не сохраняются.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from business import engines, reflex, summary
from business import webapp as webapp_mod
from business.docs_gen import build_docx
from gnu import capability, deed, keys, manifest, status as status_mod, nodes as nodes_mod, auth as auth_mod, artifacts as artifacts_mod, runner as r
from gnu import classifier as clf_mod
from gnu import router as router_mod
from gnu import status_store as status_store_mod
from gnu import modules as modules_mod
from gnu import weights as weights_mod
from gnu import surface as surface_mod
from gnu import invites as invites_mod
from gnu import ownership as ownership_mod

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
KEY_FILE = DATA / "node_key.txt"

if KEY_FILE.exists():
    NODE_PRIV = keys.load_private(KEY_FILE.read_text().strip())
else:
    NODE_PRIV, _ = keys.new_keypair()
    KEY_FILE.write_text(keys.private_b64(NODE_PRIV))

NODE_PUB = NODE_PRIV.public_key()
NODE_ID = keys.key_id(NODE_PUB)

app = FastAPI(title="GAS business MVP", version="0.1")
webapp_mod.attach(app)


class SummarizeIn(BaseModel):
    text: str
    max_sentences: int = 5


class DeedIn(BaseModel):
    capability: dict
    input_text: str
    output_text: str
    status: dict | None = None


class DeedVerifyIn(BaseModel):
    deed: dict
    capability: dict | None = None
    input_text: str | None = None
    output_text: str | None = None
    status: dict | None = None


class ReflexIn(BaseModel):
    state: list[float] | str


class StatusIn(BaseModel):
    status: dict
    known_seq: int | None = None
    max_stale_sec: int = 259200


class NodeIn(BaseModel):
    manifest: dict
    pub: str


class HeartbeatIn(BaseModel):
    node_id: str


class TaskIn(BaseModel):
    kind: str = "echo"
    payload: str = ""
    target_node: str | None = None
    text: str | None = None


class TaskResultIn(BaseModel):
    task_id: str
    node_id: str
    ok: bool = True
    output: str = ""
    metrics: dict | None = None


class AuthIn(BaseModel):
    idp: str = "web-key"
    subject: str
    ttl_s: int = 3600
    level: str = "owner"


class ArtifactIn(BaseModel):
    manifest: dict
    blob_b64: str


class ReplicateIn(BaseModel):
    target_dir: str


class RunIn(BaseModel):
    digest: str
    args: list[str] = []
    limits: dict = {}
    network: str = "none"
    allow_bridge: bool = False


class TaskRunIn(BaseModel):
    node_id: str


class PushIn(BaseModel):
    base_url: str
    token: str


class PlanIn(BaseModel):
    env: str | None = None
    digest: str | None = None


class ModuleIn(BaseModel):
    module: dict
    status: str = "available"


class WeightsIn(BaseModel):
    intent: str | None = None
    base_model: str | None = None


class InviteIn(BaseModel):
    level: str = "owner"
    ttl_sec: int = 86400


class JoinIn(BaseModel):
    code: str
    manifest: dict
    pub: str


class MintIn(BaseModel):
    digest: str
    owner: str


class TransferIn(BaseModel):
    owner: str


class TextIn(BaseModel):
    text: str


class FeedbackIn(BaseModel):
    text: str
    label: str
    source: str = "user"


CLF = None


def get_clf():
    global CLF
    if CLF is None:
        CLF = clf_mod.Tier0.load()
    return CLF


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "node_id": NODE_ID,
        "trust": "self-asserted",
        "engines": {
            "pdf_text": True,
            "ocr_images": engines.shutil.which("tesseract") is not None,
            "transcribe": _has_whisper(),
        },
    }


def _has_whisper() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


@app.get("/manifest")
def get_manifest() -> dict:
    return manifest.build(
        NODE_PRIV,
        cpu=os.environ.get("GAS_CPU", "x86_64"),
        cores=os.cpu_count() or 1,
        mem_mb=8192,
        os_kind="gas-mvp",
        os_version="0.1",
        models=[{"id": "extractive-summarizer", "sha256": "builtin"}],
        trust="self-asserted",
        node_id=NODE_ID,
    )


@app.post("/summarize")
def summarize_text(payload: SummarizeIn) -> dict:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="empty text")
    out = summary.summarize(payload.text, payload.max_sentences)
    return {"summary": out, "chars_in": len(payload.text), "chars_out": len(out)}


@app.post("/ocr")
async def ocr(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    kind = engines.detect_kind(file.filename or "", file.content_type)
    try:
        if kind == "pdf":
            text = engines.pdf_text(data)
        elif kind == "image":
            text = engines.ocr_image(data)
        else:
            text = data.decode("utf-8", errors="ignore")
    except engines.EngineMissing as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    return {"kind": kind, "text": text, "chars": len(text)}


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...), lang: str = "ru") -> dict:
    data = await file.read()
    try:
        text = engines.transcribe(data, lang)
    except engines.EngineMissing as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    return {"text": text, "chars": len(text)}


@app.post("/docs")
def make_doc(spec: dict) -> Response:
    blob = build_docx(spec)
    return Response(
        content=blob,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="document.docx"'},
    )


@app.post("/deed")
def make_deed(payload: DeedIn) -> dict:
    if payload.status is not None:
        st = status_mod.verify(payload.status, NODE_PUB)
        if not st["ok"]:
            raise HTTPException(status_code=400, detail=f"status: {st['reason']}")
        if status_mod.is_revoked(st, NODE_ID):
            raise HTTPException(status_code=400, detail="status: executor_revoked")
    return deed.build(
        NODE_PRIV,
        capability=payload.capability,
        input_text=payload.input_text,
        output_text=payload.output_text,
        runtime="gas-mvp/business",
        metrics={"chars_in": len(payload.input_text), "chars_out": len(payload.output_text)},
    )


@app.post("/deed/verify")
def verify_deed(payload: DeedVerifyIn) -> JSONResponse:
    if payload.status is not None:
        st = status_mod.verify(payload.status, NODE_PUB)
        if not st["ok"]:
            return JSONResponse({"ok": False, "reason": "status_" + st["reason"]}, status_code=400)
        if status_mod.is_revoked(st, NODE_ID):
            return JSONResponse({"ok": False, "reason": "executor_revoked"}, status_code=400)
    res = deed.verify(
        payload.deed,
        NODE_PUB,
        capability=payload.capability,
        input_text=payload.input_text,
        output_text=payload.output_text,
    )
    return JSONResponse(res, status_code=200 if res["ok"] else 400)


@app.get("/node_pub")
def node_pub() -> dict:
    return {"node_id": NODE_ID, "pub": keys.public_b64(NODE_PUB)}


@app.get("/reflex/status")
def reflex_status() -> dict:
    return reflex.status()


@app.post("/reflex")
def reflex_infer(payload: ReflexIn) -> dict:
    if not reflex.available():
        raise HTTPException(status_code=501, detail="reflex core not installed on this node")
    return reflex.infer(payload.state)


@app.get("/status")
def get_status() -> dict:
    return status_mod.build(NODE_PRIV, seq=1, revoked=[], ttl_sec=86400)


@app.post("/status/verify")
def verify_status(payload: StatusIn) -> JSONResponse:
    res = status_mod.verify(payload.status, NODE_PUB, known_seq=payload.known_seq,
                            max_stale_sec=payload.max_stale_sec)
    out = {k: (sorted(v) if isinstance(v, set) else v) for k, v in res.items()}
    return JSONResponse(out, status_code=200 if res["ok"] else 400)


@app.post("/nodes/register")
def register_node(payload: NodeIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=1)
    subject = chk.get("subject") if chk.get("ok") else None
    pub = keys.load_public(payload.pub)
    if not manifest.verify(payload.manifest, pub):
        raise HTTPException(status_code=400, detail="bad manifest signature")
    node_id = payload.manifest.get("node_id")
    if not node_id:
        raise HTTPException(status_code=400, detail="node_id required")
    return nodes_mod.register(node_id, payload.manifest, payload.pub, subject)


@app.post("/nodes/heartbeat")
def node_heartbeat(payload: HeartbeatIn) -> dict:
    if not nodes_mod.heartbeat(payload.node_id):
        raise HTTPException(status_code=404, detail="unknown node")
    return {"ok": True}


@app.get("/nodes")
def list_nodes() -> dict:
    return {"nodes": nodes_mod.nodes()}


@app.post("/artifacts")
def artifact_save(payload: ArtifactIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    try:
        return artifacts_mod.save(payload.manifest, artifacts_mod.from_b64(payload.blob_b64),
                                  require_signature=True)
    except artifacts_mod.ArtifactError as exc:
        code = 409 if exc.code == "artifact_digest_mismatch" else 400
        raise HTTPException(status_code=code, detail=exc.code) from exc


@app.get("/artifacts")
def artifact_list() -> dict:
    return {"artifacts": artifacts_mod.list_all()}


@app.get("/artifacts/{digest}")
def artifact_get(digest: str) -> dict:
    man = artifacts_mod.get(digest)
    if not man:
        raise HTTPException(status_code=404, detail="artifact_missing")
    return man


@app.get("/artifacts/{digest}/blob")
def artifact_blob(digest: str) -> Response:
    path = artifacts_mod.blob_path(digest)
    if not path.exists():
        raise HTTPException(status_code=404, detail="artifact_missing")
    return Response(content=path.read_bytes(), media_type="application/octet-stream")


@app.post("/artifacts/{digest}/replicate")
def artifact_replicate(digest: str, payload: ReplicateIn) -> dict:
    try:
        return artifacts_mod.replicate(digest, payload.target_dir)
    except artifacts_mod.ArtifactError as exc:
        raise HTTPException(status_code=404 if exc.code == "artifact_missing" else 409,
                            detail=exc.code) from exc


@app.post("/artifacts/{digest}/unpin")
def artifact_unpin(digest: str) -> dict:
    return {"ok": artifacts_mod.unpin(digest)}


@app.post("/artifacts/{digest}/push")
def artifact_push(digest: str, payload: PushIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    res = artifacts_mod.push_remote(digest, payload.base_url, payload.token)
    if not res["ok"]:
        status = 404 if res["status"] == 0 and "missing" in str(res.get("detail")) else 409
        raise HTTPException(status_code=status, detail=res)
    return res


@app.post("/run")
def run_artifact(payload: RunIn, authorization: str | None = Header(default=None)) -> dict:
    """HTTP-запуск артефакта: только A2+ и не отозван; всегда mode=auto, сеть только none."""
    _api_guard(authorization, min_level=2)
    if payload.network != "none":
        raise HTTPException(status_code=403, detail="network_denied")
    # HTTP никогда не запрашивает local-unsafe: только docker, иначе sandbox_unavailable
    res = r.run(payload.digest, payload.args, payload.limits,
                network="none", allow_bridge=False, mode="auto")
    _raise_if_denied(res)
    return res


@app.post("/classify")
def classify_text(payload: TextIn) -> dict:
    return get_clf().predict(payload.text)


@app.post("/route")
def route_text(payload: TextIn) -> dict:
    return router_mod.route(payload.text, get_clf())


@app.post("/feedback")
def feedback(payload: FeedbackIn) -> dict:
    clf = get_clf()
    clf.fit(payload.text, payload.label)
    meta = clf.save()
    row = {"text": payload.text[:500], "label": payload.label, "source": payload.source}
    path = clf_mod.ROOT / "feedback.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"ok": True, **meta}


@app.post("/tasks/plan")
def tasks_plan(payload: PlanIn) -> dict:
    node = nodes_mod.choose(payload.env, payload.digest)
    if not node:
        raise HTTPException(status_code=404, detail="no_suitable_node")
    return {"node_id": node["node_id"], "env": payload.env,
            "last_seen": node["last_seen"]}


@app.post("/tasks/run")
def tasks_run(payload: TaskRunIn, authorization: str | None = Header(default=None)) -> dict:
    """Узел берёт задачу и исполняет её через runner (container → docker, fail-closed).

    До T4 (отдельный агент узла) исполнение идёт на хабе: без docker задача получает
    детерминированный отказ sandbox_unavailable. Локальный тестовый профиль —
    только при GAS_RUNNER_ALLOW_LOCAL=1 (тогда runner получает mode='local-unsafe').
    """
    chk = _api_guard(authorization, min_level=2)
    if not nodes_mod.get(payload.node_id):
        raise HTTPException(status_code=404, detail="unknown node")

    task = nodes_mod.claim(payload.node_id, chk.get("subject"))
    if not task:
        return {"task": None}

    if task["kind"] != "container":
        nodes_mod.finish(task["id"], f"unsupported kind: {task['kind']}", False, payload.node_id)
        return {"task": task, "result": {"ok": False, "code": "unsupported_kind"}}

    try:
        spec = json.loads(task.get("payload") or "{}")
    except Exception:
        spec = {}

    # локальный тестовый профиль — только явный opt-in через ENV; сеть задачи не открываем
    run_mode = r.LOCAL_MODE if os.environ.get(r.LOCAL_ENV) == "1" else "auto"
    res = r.run(spec.get("digest", ""), spec.get("args"), spec.get("limits"),
                network=spec.get("network", "none"), allow_bridge=False, mode=run_mode)
    metrics = {k: res.get(k) for k in ("elapsed_ms", "mode", "digest", "exit_code") if k in res}
    # уже взятую задачу завершаем failed с кодом отказа
    nodes_mod.finish(task["id"], json.dumps(res, ensure_ascii=False), bool(res.get("ok")),
                     payload.node_id, metrics)
    _raise_if_denied(res, include_artifact=False)
    return {"task": task, "result": res}


@app.post("/auth")
def auth_issue(payload: AuthIn) -> dict:
    """Выдача токена отключена по умолчанию: 403 issuer_off до доверенной выдачи (T2).

    Включается только в локальном тестовом профиле: GAS_AUTH_ISSUE=1.
    """
    if os.environ.get("GAS_AUTH_ISSUE") != "1":
        raise HTTPException(status_code=403, detail="issuer_off")
    token = auth_mod.issue(NODE_PRIV, payload.idp, payload.subject, payload.ttl_s, payload.level)
    return {"token": token, "level": payload.level, "ttl_s": payload.ttl_s}


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1]
    return None


def _api_guard(authorization: str | None, min_level: int = 2) -> dict:
    """Общий guard для /run и /tasks/run: 401 unauthorized, 403 denied/revoked.

    @belief [POSTCONDITION] при отказе возврат не происходит — только HTTPException.
    @return проверенный токен (subject/level/lvl) для дальнейших проверок.
    """
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=min_level)
    if not chk.get("ok"):
        if chk.get("reason") == "insufficient_level":
            raise HTTPException(status_code=403, detail="denied")
        raise HTTPException(status_code=401, detail="unauthorized")
    rev = status_store_mod.check(chk.get("subject"))
    if not rev.get("ok"):
        detail = "revoked" if rev.get("reason") == "revoked" else "denied"
        raise HTTPException(status_code=403, detail=detail)
    return chk


_DENIED_403 = {"mode_denied", "network_denied"}
_UNAVAILABLE_409 = {"sandbox_unavailable", "timeout"}
_ARTIFACT_409 = {"artifact_missing", "artifact_digest_mismatch", "bad_manifest"}


def _raise_if_denied(res: dict, include_artifact: bool = True) -> None:
    """Переводит код отказа runner в HTTP: политика → 403, недоступность/таймаут → 409.

    Для /tasks/run ошибки артефакта остаются в теле ответа (задача уже помечена failed),
    для /run они дополнительно дают 409, как и раньше.
    """
    if res.get("ok"):
        return
    code = res.get("code")
    if code in _DENIED_403:
        raise HTTPException(status_code=403, detail=code)
    if code in _UNAVAILABLE_409 or (include_artifact and code in _ARTIFACT_409):
        raise HTTPException(status_code=409, detail=code)


def _ensure_not_revoked(chk: dict) -> None:
    res = status_store_mod.check(chk.get("subject"))
    if not res.get("ok"):
        raise HTTPException(status_code=403, detail=res.get("reason"))


@app.post("/invites")
def invites_create(payload: InviteIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    try:
        return invites_mod.create(payload.level, payload.ttl_sec, chk.get("subject"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/join")
def join(payload: JoinIn) -> dict:
    inv = invites_mod.peek(payload.code)
    if not inv:
        raise HTTPException(status_code=404, detail="invite_invalid")
    pub = keys.load_public(payload.pub)
    if not manifest.verify(payload.manifest, pub):
        raise HTTPException(status_code=400, detail="bad_manifest_signature")
    node_id = payload.manifest.get("node_id")
    if not node_id:
        raise HTTPException(status_code=400, detail="node_id_required")
    node = nodes_mod.register(node_id, payload.manifest, payload.pub, inv.get("subject"))
    invites_mod.consume(payload.code, node_id)
    tok = auth_mod.issue(NODE_PRIV, "invite", inv.get("subject") or node_id,
                         ttl_s=3600, level=inv.get("level", "owner"))
    return {"node": node, "token": tok, "level": inv.get("level")}


@app.post("/tokens")
def tokens_mint(payload: MintIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    try:
        return ownership_mod.mint(NODE_PRIV, payload.digest, payload.owner)
    except ownership_mod.TokenError as exc:
        raise HTTPException(status_code=400, detail=exc.code) from exc


@app.post("/tokens/{token_id}/transfer")
def token_transfer(token_id: str, payload: TransferIn,
                   authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    try:
        return ownership_mod.transfer(NODE_PRIV, token_id, payload.owner)
    except ownership_mod.TokenError as exc:
        raise HTTPException(status_code=404 if exc.code == "token_missing" else 400,
                            detail=exc.code) from exc


@app.get("/tokens/{token_id}")
def token_get(token_id: str) -> dict:
    t = ownership_mod.get(token_id)
    if not t:
        raise HTTPException(status_code=404, detail="token_missing")
    return t


@app.get("/tokens")
def token_list() -> dict:
    return {"tokens": ownership_mod.list_all()}


@app.get("/bootstrap")
def bootstrap() -> dict:
    return {
        "spec_version": "1.0",
        "core": {"kind": "classifier", "max_bytes": 1572864},
        "guarantees": [
            {"id": "classify", "needs": "cpu"},
            {"id": "docx", "needs": "cpu"},
            {"id": "state", "needs": "cpu"},
        ],
        "catalogs": {
            "artifacts": len(artifacts_mod.list_all()),
            "modules": len(modules_mod.list_all()),
        },
        "links": {"state": "/surface/state", "bits": "/surface/bits", "tasks": "/tasks"},
        "planes": {"personal": "local-first", "global": "opt-in"},
    }


@app.get("/nodes/{node_id}/launch")
def node_launch(node_id: str) -> dict:
    node = nodes_mod.get(node_id)
    if not node:
        raise HTTPException(status_code=404, detail="unknown_node")
    man = node.get("manifest") or {}
    display = dict(man.get("display") or {})
    display.setdefault("surface", "web")
    display.setdefault("uri", "/surface/state")
    display.setdefault("auth", "required")
    display.setdefault("size_class", "text")
    display.setdefault("title", node_id)
    display["node_id"] = node_id
    display["status"] = node.get("status")
    return {"node_id": node_id, "display": display}


@app.get("/surface/state")
def surface_state(authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=1)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    catalog = [{"id": a.get("id"), "name": a.get("id"), "kind": a.get("kind")}
               for a in artifacts_mod.list_all()]
    return surface_mod.build_state(chk.get("subject") or "", chk.get("level") or "guest",
                                   int(chk.get("lvl") or 0), nodes_mod.nodes(),
                                   nodes_mod.tasks(), nodes_mod.aggregate_metrics(), catalog)


@app.get("/surface/{mode}")
def surface(mode: str):
    if mode not in surface_mod.MODES:
        raise HTTPException(status_code=400, detail="unknown_surface")
    tasks = nodes_mod.tasks()
    body = surface_mod.render(tasks, mode)
    if mode == "html":
        return Response(content=body, media_type="text/html; charset=utf-8")
    if mode == "text":
        return Response(content=body, media_type="text/plain; charset=utf-8")
    if mode == "bits":
        return Response(content=body, media_type="text/plain; charset=utf-8")
    return {"tasks": body}


@app.get("/metrics/nodes")
def metrics_nodes() -> dict:
    return {"nodes": nodes_mod.aggregate_metrics()}


@app.post("/weights/route")
def weights_route(payload: WeightsIn) -> dict:
    return weights_mod.route(payload.intent, modules_mod.list_all(), payload.base_model)


@app.get("/modules")
def modules_list(type: str | None = None, status: str | None = None) -> dict:
    return {"modules": modules_mod.list_all(type_=type, status=status)}


@app.post("/modules")
def modules_register(payload: ModuleIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    module = dict(payload.module)
    module.setdefault("status", payload.status)
    try:
        return modules_mod.register(module)
    except modules_mod.ModuleError as exc:
        code = 409 if exc.code == "license_denied" else 400
        raise HTTPException(status_code=code, detail=exc.code) from exc


@app.post("/modules/{mid}/status")
def modules_status(mid: str, status: str, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    try:
        return modules_mod.set_status(mid, status)
    except modules_mod.ModuleError as exc:
        raise HTTPException(status_code=404 if exc.code == "module_missing" else 400,
                            detail=exc.code) from exc


@app.get("/status/current")
def status_current() -> dict:
    st = status_store_mod.load()
    if not st:
        raise HTTPException(status_code=404, detail="no_status_list")
    return st


@app.post("/status/publish")
def status_publish(payload: StatusIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    res = status_store_mod.publish(payload.status, NODE_PUB)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("reason", "bad_status"))
    return res


@app.post("/tasks")
def create_task(payload: TaskIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    _ensure_not_revoked(chk)
    intent = None
    if payload.text:
        try:
            intent = router_mod.route(payload.text, get_clf())
        except Exception as exc:  # noqa: BLE001
            intent = {"label": None, "source": "error", "detail": str(exc)[:120]}
    task = nodes_mod.add_task(payload.kind, payload.payload, chk.get("subject"),
                              chk.get("level"), payload.target_node)
    if intent is not None:
        task["intent"] = intent.get("label")
        task["intent_source"] = intent.get("source")
        task["intent_margin"] = intent.get("margin")
        nodes_mod.update_task(task["id"], intent=intent.get("label"),
                              intent_source=intent.get("source"),
                              intent_margin=intent.get("margin"))
    return task


@app.get("/tasks")
def list_tasks() -> dict:
    return {"tasks": nodes_mod.tasks()}


@app.post("/tasks/claim")
def claim_task(payload: HeartbeatIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    if not nodes_mod.get(payload.node_id):
        raise HTTPException(status_code=404, detail="unknown node")
    t = nodes_mod.claim(payload.node_id, chk.get("subject"))
    if not t:
        return {"task": None}
    return {"task": t}


@app.post("/tasks/result")
def task_result(payload: TaskResultIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=2)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    res = nodes_mod.finish(payload.task_id, payload.output, payload.ok, payload.node_id,
                           payload.metrics)
    if res == "unknown":
        raise HTTPException(status_code=404, detail="unknown task")
    if res == "not_claimed":
        raise HTTPException(status_code=409, detail="task is not claimed")
    if res == "wrong_node":
        raise HTTPException(status_code=403, detail="task claimed by another node")
    return {"ok": True}

# --- GOS-core v0.1: реестр типизированных действий ---
from gnu import actions as actions_mod  # noqa: E402


class ActionValidateIn(BaseModel):
    action: str
    payload: dict = {}
    level: int = 0
    confirmed: bool = False


@app.get("/actions")
def actions_list() -> dict:
    return {"actions": actions_mod.list_actions()}


@app.post("/actions/validate")
def actions_validate(payload: ActionValidateIn) -> dict:
    return actions_mod.validate(payload.action, payload.payload, payload.level, payload.confirmed)


class ActionRunIn(BaseModel):
    action: str
    payload: dict = {}
    confirmed: bool = False


@app.post("/actions/run")
def actions_run(req: ActionRunIn, authorization: str | None = Header(default=None)) -> dict:
    chk = auth_mod.require(_bearer(authorization), NODE_PUB, min_level=0)
    if not chk["ok"]:
        raise HTTPException(status_code=401, detail=chk["reason"])
    res = actions_mod.run(req.action, req.payload, int(chk.get("lvl") or 0), req.confirmed)
    if res.get("ok") and "result" in res:
        cap = {"subject": chk.get("subject"), "level": chk.get("level"), "action": req.action}
        output_text = res["result"] if isinstance(res["result"], str) else json.dumps(res["result"], sort_keys=True, ensure_ascii=False)
        input_text = json.dumps(req.payload, sort_keys=True, ensure_ascii=False)
        res["deed"] = deed.build(NODE_PRIV, capability=cap, input_text=input_text, output_text=output_text,
                                 runtime="gas-gos/actions", metrics={"action": req.action, "bytes": len(output_text)})
    return res
