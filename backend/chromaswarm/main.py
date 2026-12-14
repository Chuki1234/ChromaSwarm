"""FastAPI + WebSocket server driving the LangGraph pipeline.

Client -> server (JSON):
  {"type": "answer", "value": <str | object>}   # resumes the pending interrupt
Server -> client:
  {"type": "state", "state": {...}, "question": {...} | null, "notice": str | null,
   "missing": [...], "tools": [...], "clarity_score": float, "finished": bool}
  {"type": "error", "message": "..."}
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

from chromaswarm.clone.checkpoints import SupabaseCloneSaver
from chromaswarm.clone.history import CloneHistory, resumable
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.middleware.cors import CORSMiddleware

from chromaswarm.agents.chat import LLMChat, RuleChat
from chromaswarm.attachments import AttachmentStore, MAX_FILE_BYTES, MAX_FILES, SAFE_ID, public_rows, apply_to_state
from chromaswarm.attachment_repository import StorageUnavailable, repository as attachment_repository
from chromaswarm.agents.consultant import RuleBasedConsultant
from chromaswarm.agents.llm import LLMConfig, LLMError, OpenAICompatChat, provider_down
from chromaswarm.agents.web_search import build_web_search
from chromaswarm.agents.llm_consultant import LLMConsultant
from chromaswarm.build.runtime import LocalBuildRuntime
from chromaswarm.agents.brief import build_brief_reader
from chromaswarm.agents.creative_director import build_director
from chromaswarm.developer.copywriter import build_copywriter
from chromaswarm.developer.photo_bot import build_photo_bot
from chromaswarm.developer import photo_search
from chromaswarm.design.reference_vision import build_screenshot_reader
from chromaswarm.developer.stylist import build_stylist
from chromaswarm.qa.section_eye import build_section_eye
from chromaswarm.developer import publish, uploads
from chromaswarm.developer.template import app_dir_for, template_zip
from chromaswarm.clone.preview import page_preview
from chromaswarm.clone.viewer import PageViewer, app_dir, page_link
from chromaswarm.playwright_engine.style_dna_scraper import scrape_url
from chromaswarm.playwright_engine.user_browser import user_browser
from chromaswarm.state_machine.graph import SERDE, Deps, PipelineRunner, handover_options
from chromaswarm.state_machine.pipeline_state import BuildMode, GateError, Step, tools_for

BUILD_STEPS = {Step.B8_DESIGN, Step.B9_DEVELOP, Step.B10_INTEGRATE, Step.B11_MASTER_QA}

log = logging.getLogger(__name__)

# backend/.env (optional) - real environment variables take precedence
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

WORKSPACES = Path(__file__).resolve().parents[2] / "workspaces"


def build_runtime(env: dict[str, str] | None = None) -> LocalBuildRuntime | None:
    """B8-B10 run by default; CHROMASWARM_BUILD=0 stops after B7, CHROMASWARM_HEADED=0 hides the browser.
    A visible build runs in a tab of the user's own browser (CHROMASWARM_BROWSER, playwright_engine/user_browser.py)."""
    env = dict(os.environ if env is None else env)
    if env.get("CHROMASWARM_BUILD", "1") == "0":
        return None
    return LocalBuildRuntime(WORKSPACES, headed=env.get("CHROMASWARM_HEADED", "1") != "0")


build = build_runtime()
viewer = PageViewer(WORKSPACES, build)  # the permanent link to each Clone session's page (clone/viewer.py)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await viewer.stop_all()
    if build:
        await build.close_all()  # never leave `next dev` processes behind
    await user_browser.close()  # let go of the user's browser
    with contextlib.suppress(Exception):  # Clone states still on their way to Supabase get a chance to arrive
        await asyncio.wait_for(asyncio.gather(history.flush(), saver.flush_all() if saver else asyncio.sleep(0)), 45)
    await runner.close()


app = FastAPI(title="ChromaSwarm Orchestrator", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def build_consultant(env: dict[str, str] | None = None):
    """LLM consultant when CHROMASWARM_LLM_MODEL is set, otherwise the rule-based baseline."""
    cfg = LLMConfig.from_env(env)
    if cfg is None:
        return RuleBasedConsultant()
    return LLMConsultant(OpenAICompatChat(cfg))


def build_chat(env: dict[str, str] | None = None):
    """Creative-mode chat agent: LLM when configured (text role), otherwise answers go straight through."""
    cfg = LLMConfig.from_env(env)
    if cfg is None:
        return RuleChat()
    return LLMChat(OpenAICompatChat(cfg.for_role("text")))


consultant = build_consultant()
chat_agent = build_chat()
web_search = build_web_search()  # composer "Tìm kiếm trên mạng"; None without an OpenRouter model
log.warning("ChromaSwarm consultant: %s", getattr(consultant, "name", "rule-based"))
def state_db(env: dict[str, str] | None = None) -> Path | None:
    """Where sessions are saved (SQLite) so they survive a restart; CHROMASWARM_STATE_DB="" keeps them in memory."""
    env = dict(os.environ if env is None else env)
    value = env.get("CHROMASWARM_STATE_DB")
    if value is None:
        return WORKSPACES / ".state" / "sessions.sqlite"
    return Path(value) if value.strip() else None


DEPS = Deps(consultant=consultant, scrape=scrape_url, build=build, copywriter=build_copywriter(), photo_bot=build_photo_bot(),
                              brief_reader=build_brief_reader(), creative_director=build_director(), screenshot_reader=build_screenshot_reader(),
                              stylist=build_stylist(), section_eye=build_section_eye(),
                              compose=os.environ.get("CHROMASWARM_COMPOSE") == "1")
# Clone threads' graph state lives in Supabase when it is set up (clone/checkpoints.py): a restart picks a
# Clone session up exactly where it stopped, Creative threads stay in memory. Without Supabase settings every
# session is saved to SQLite (state_db).
history = CloneHistory()
saver = SupabaseCloneSaver(serde=SERDE, store=history) if history.enabled else None
runner = PipelineRunner(DEPS, checkpointer=saver) if saver else PipelineRunner(DEPS, db_path=state_db())


def to_message(snap: dict) -> dict:
    p = snap["pipeline"]
    return {
        "type": "state",
        "state": p.model_dump(mode="json"),
        "question": snap["question"],
        "notice": snap["notice"],
        "finished": snap["finished"],
        "missing": p.missing_for_exit(),
        "tools": sorted(tools_for(p.step)),
        "clarity_score": p.pillars.clarity_score,
        "running": snap["question"] is None and not snap["finished"],
        # The AI provider refused (402 credit used up / 401 bad key): the Studio says the page is built by the rules
        "ai_down": provider_down(),
        "web_search": web_search is not None,
        # Files sent from the composer are stored (Supabase set up): B4 does not ask for images and a logo again
        "cloud_files": attachment_repository().enabled,
    }


@app.get("/clone/preview")
async def clone_preview(url: str) -> dict:
    """First-screen screenshot + title of a reference page, shown under the link before it is read."""
    from chromaswarm.state_machine.pipeline_state import Reference
    try:
        target = Reference.model_validate({"url": url}).url
    except ValueError:
        raise HTTPException(status_code=422, detail="Link chưa hợp lệ.") from None
    try:
        return (await page_preview(str(target))).model_dump()
    except Exception as e:  # noqa: BLE001 — unreachable / blocked page: the form still works without a preview
        raise HTTPException(status_code=502, detail=f"Không mở được trang: {str(e)[:120]}") from None


@app.get("/sessions/{session_id}/template.zip")
def download_template(session_id: str) -> Response:
    """The built page as a ready-to-fill template (content/ for words, public/images/ for photos)."""
    app_dir = app_dir_for(build.root, session_id) if build else None
    if app_dir is None:
        raise HTTPException(status_code=404, detail="Chưa có trang nào được dựng cho phiên này.")
    return Response(template_zip(app_dir), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="chromaswarm-{session_id}.zip"'})


_SAFE_SESSION = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_SAFE_SHOT = re.compile(r"^[a-z0-9-]{1,80}-(ref|clone)\.jpg$")


@app.get("/sessions/{session_id}/inspection/{name}")
def reference_inspection(session_id: str, name: str) -> Response:
    if not _SAFE_SESSION.fullmatch(session_id) or not re.fullmatch(r"inspection\.json|(?:media-m\d+|section-\d+)\.jpg", name):
        raise HTTPException(status_code=404, detail="Không có dữ liệu dò này.")
    path = WORKSPACES / session_id / "artifacts" / "inspection" / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Chưa có dữ liệu dò trang.")
    return Response(path.read_bytes(), media_type="application/json" if name.endswith(".json") else "image/jpeg",
                    headers={"Cache-Control":"no-store"})


@app.get("/sessions/{session_id}/compare/{name}")
def compare_shot(session_id: str, name: str) -> Response:
    """Clone B11 1:1 acceptance: one section of the reference or of the rebuild (side by side in the Studio)."""
    if not _SAFE_SESSION.match(session_id) or not _SAFE_SHOT.match(name):
        raise HTTPException(status_code=404, detail="Không có ảnh này.")
    path = WORKSPACES / session_id / "artifacts" / "compare" / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không có ảnh này.")
    return Response(path.read_bytes(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get('/sessions/{session_id}/experience/{name:path}')
def experience_artifact(session_id: str, name: str) -> Response:
    """Only the native audit's public evidence, never arbitrary workspace/app files."""
    import mimetypes
    if (not _SAFE_SESSION.fullmatch(session_id)
            or not re.fullmatch(r'[A-Za-z0-9_@/.-]+\.(?:html|json|md|jpg|webm)',name)
            or any(p in ('.','..','')for p in name.split('/'))):
        raise HTTPException(status_code=404,detail='Không có artifact kiểm chứng này.')
    root=(WORKSPACES/session_id/'artifacts/experience').resolve()
    path=(root/name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404,detail='Chưa có artifact kiểm chứng này.')
    return FileResponse(path,media_type=mimetypes.guess_type(path.name)[0]or'application/octet-stream',
                        headers={'Cache-Control':'no-store'})


@app.post("/sessions/{session_id}/publish/{target}")
async def publish_site(session_id: str, target: str, body: dict | None = None) -> dict:
    """After handover: the built app on Vercel (live link) or GitHub (private repository), with the
    user's own token from backend/.env. Only a user click in the Studio calls this."""
    app_dir = app_dir_for(build.root, session_id) if build else None
    if app_dir is None:
        raise HTTPException(status_code=404, detail="Chưa có trang nào được dựng cho phiên này.")
    snap = await runner.snapshot(session_id)
    p = snap["pipeline"]
    if not p or not (p.qa_passed or p.escalated_to_user):
        raise HTTPException(status_code=409, detail="Trang chưa qua Master QA — đợi dựng xong rồi xuất bản.")
    from chromaswarm.agents.consultant import project_title
    name = str((body or {}).get("name") or (p.brief or {}).get("brand") or project_title(p.raw_prompt or "", limit=40))
    fn = {"vercel": publish.vercel, "github": publish.github}.get(target)
    if fn is None:
        raise HTTPException(status_code=404, detail="Chỉ hỗ trợ xuất bản lên Vercel hoặc GitHub.")
    try:
        return (await fn(app_dir, name)).model_dump()
    except publish.PublishError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None


@app.get("/sessions/{session_id}/shots/{name}")
def section_shot(session_id: str, name: str) -> FileResponse:
    """B9 eyes: a section screenshot (desktop / mobile) shown in the Studio next to its verdict."""
    import re
    if not uploads.SAFE_SESSION.match(session_id) or not re.fullmatch(r"[a-z0-9-]{1,80}-v\d-(desktop|mobile)\.jpg", name):
        raise HTTPException(status_code=404, detail="Không có ảnh này.")
    path = WORKSPACES / session_id / "artifacts" / "shots" / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không có ảnh này.")
    return FileResponse(path, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})


@app.post("/sessions/{session_id}/uploads")
async def upload_asset(session_id: str, kind: str = Form(...), file: UploadFile = File(...)) -> dict:
    """B4: the user's logo, product photo or reference screenshot (raster images only, checked by content)."""
    data = await file.read(uploads.MAX_BYTES + 1)
    try:
        saved = uploads.save(WORKSPACES, session_id, kind, data)
    except uploads.UploadError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return {**saved.model_dump(), "url": f"/sessions/{session_id}/uploads/{saved.name}"}


@app.get("/sessions/{session_id}/uploads/{name}")
def uploaded_file(session_id: str, name: str) -> FileResponse:
    path = uploads.resolve(WORKSPACES, session_id, name)
    if path is None:
        raise HTTPException(status_code=404, detail="Không có file này.")
    return FileResponse(path, media_type=uploads.media_type(path),
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})


_SAFE_SKETCH = re.compile(r"^(?:(ref|built|shot|fbuilt|fshot|source|outline)-\d{2,3}\.jpg|manifest\.json)$")


@app.get("/sessions/{session_id}/sketch/{name}")
def sketch_shot(session_id: str, name: str) -> Response:
    """Separate section screenshots/sketches and their manifest; legacy B10 comparisons stay readable."""
    if not uploads.SAFE_SESSION.match(session_id) or not _SAFE_SKETCH.match(name):
        raise HTTPException(status_code=404, detail="Không có ảnh này.")
    path = WORKSPACES / session_id / "artifacts" / "sketch" / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Không có ảnh này.")
    return Response(path.read_bytes(), media_type="application/json" if name == "manifest.json" else "image/jpeg",
                    headers={"Cache-Control": "no-store"})


@app.get("/sessions/{session_id}/page")
async def session_page(session_id: str):
    """The Clone page of a session, any time later: the link Chroma sent in the chat. Redirects to a dev server for
    that session's app (the build's own while it runs, otherwise one started now — the first open takes a moment)."""
    url = await viewer.url(session_id) if _SAFE_SESSION.match(session_id) else None
    if url is None:
        return HTMLResponse(
            "<!doctype html><meta charset=utf-8><title>Không còn trang</title><body style=\"font:16px/1.6 system-ui;"
            "max-width:560px;margin:15vh auto;padding:0 16px\"><h1 style=\"font-size:24px\">Không tìm thấy trang của phiên này</h1>"
            "<p>Mã nguồn của phiên không còn trong thư mục workspaces trên máy này (đã xoá, hoặc phiên chạy ở máy khác).</p>",
            status_code=404)
    return RedirectResponse(url, status_code=307)


LINKS_SENT: dict[str, str] = {}  # session -> the build already announced (one message per finished build)


async def announce_page(session_id: str, snap: dict) -> None:
    """Clone: once a build is over — whatever the verdict — Chroma sends the page's permanent link as a chat
    message (also saved with the conversation, so a reopened session still has it)."""
    p, q = snap.get("pipeline"), snap.get("question") or {}
    if p is None or p.mode is not BuildMode.CLONE or not p.preview_url:
        return
    over = q.get("kind") == "handover" or bool(p.build_error) or snap.get("finished")
    if not over or app_dir(WORKSPACES, session_id) is None:
        return
    v = p.clone_verdict or {}
    key = f"{len(p.page_routes)}|{p.compare_rounds}|{v.get('title')}|{p.qa_summary}|{p.build_error}"
    if LINKS_SENT.get(session_id) == key:
        return
    LINKS_SENT[session_id] = key
    link = page_link(session_id)
    mark = {"success": "✅", "close": "🟡", "failed": "❌"}.get(v.get("status", ""), "")
    result = f"{mark} {v['title']}." if v.get("title") else ("Master QA đạt." if p.qa_passed else "Master QA chưa đạt hết.")
    if p.build_error:
        result = f"Bản dựng dừng giữa chừng ({p.build_error[:120]}) — trang xem được tới phần đã dựng."
    text = f"Trang clone đã dựng xong. {result}\nXem lại trang bất cứ lúc nào: {link}"
    payload = {"url": link, "status": v.get("status") or ("error" if p.build_error else None)}
    await broadcast(session_id, {"type": "page_link", "text": text, **payload})
    await history.add_message(session_id, "assistant", "page_link", text, p.step.value, payload=payload)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "consultant": getattr(consultant, "name", "rule-based"),
            "chat": getattr(chat_agent, "name", "rule-based"), "build": build is not None,
            "web_search": web_search is not None}


# Every open Studio tab of a session, and one lock per session so an answer from the Studio
# and a B12 choice clicked in the browser window can never resume the graph at the same time.
CLIENTS: dict[str, set[WebSocket]] = defaultdict(set)
RUNNING: set[str] = set()  # sessions whose graph is running in this process right now


def attachment_store(session: str) -> AttachmentStore:
    try:
        return AttachmentStore(WORKSPACES, session)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


async def attachments_editable(session: str, *, deleting: bool = False) -> None:
    if session in RUNNING:
        if deleting:
            raise HTTPException(409, "Có thể xóa file đã gửi khi Chroma xử lý xong bước hiện tại.")
        raise HTTPException(409, "Chroma đang xử lý. Bạn đính kèm file khi bước hiện tại hoàn tất nhé.")
    snap = await runner.snapshot(session)
    p = snap.get("pipeline")
    if p and p.step in BUILD_STEPS and deleting:
        raise HTTPException(409, "Có thể xóa file đã gửi khi Chroma dựng và kiểm tra trang xong.")
    if p and (p.step in BUILD_STEPS or (p.handover_closed and not deleting)):
        raise HTTPException(409, "Bạn đính kèm file trước khi dựng hoặc ở bước tinh chỉnh trang.")


@app.exception_handler(StorageUnavailable)
async def storage_unavailable(_request: Request, exc: StorageUnavailable):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503, content={"detail": str(exc)})


def validate_submission_id(value: str) -> None:
    if not SAFE_ID.fullmatch(value):
        raise HTTPException(422, "Mã lần gửi/file không hợp lệ.")


@app.post("/sessions/{session_id}/submissions")
async def begin_submission(session_id: str, body: dict) -> dict:
    store = attachment_store(session_id)
    mid, ids, payload = str(body.get("id", "")), body.get("file_ids", []), body.get("payload")
    validate_submission_id(mid)
    if not isinstance(ids, list) or len(ids) > MAX_FILES or len(set(str(i) for i in ids)) != len(ids):
        raise HTTPException(422, "Danh sách file không hợp lệ.")
    for id_ in ids:
        if not isinstance(id_, str):
            raise HTTPException(422, "Mã file không hợp lệ.")
        validate_submission_id(id_)
    if not isinstance(payload, dict) or payload.get("type") not in {"chat", "answer", "creative_prompt", "clone_source", "attachments"}:
        raise HTTPException(422, "Nội dung lần gửi không hợp lệ.")
    import json
    if len(json.dumps(payload)) > 100000:
        raise HTTPException(422, "Nội dung tin nhắn quá dài.")
    async with LOCKS[session_id]:
        await attachments_editable(session_id)
        try:
            row = await asyncio.to_thread(store.repo.begin, session_id, mid, payload, ids)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
    return {"submission": row}


@app.post("/sessions/{session_id}/submissions/{mid}/commit")
async def commit_submission(session_id: str, mid: str) -> dict:
    validate_submission_id(mid)
    store = attachment_store(session_id)
    async with LOCKS[session_id]:
        await attachments_editable(session_id)
        try:
            row = await asyncio.to_thread(store.repo.commit, session_id, mid)
        except (ValueError, KeyError) as e:
            raise HTTPException(422, str(e)) from None
        files = await asyncio.to_thread(public_rows, store)
    return {"submission": row, "attachments": files}


@app.delete("/sessions/{session_id}/submissions/{mid}")
async def abandon_submission(session_id: str, mid: str) -> dict:
    validate_submission_id(mid)
    store = attachment_store(session_id)
    async with LOCKS[session_id]:
        await attachments_editable(session_id)
        try:
            await asyncio.to_thread(store.repo.abandon, session_id, mid)
        except FileNotFoundError:
            pass  # A lost DELETE response may be retried safely.
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
    return {"abandoned": mid}


@app.get("/sessions/{session_id}/submissions/{mid}")
def get_submission(session_id: str, mid: str) -> dict:
    validate_submission_id(mid)
    try:
        return {"submission": attachment_store(session_id).repo.submission(session_id, mid)}
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from None


@app.get("/sessions/{session_id}/attachments")
def list_attachments(session_id: str) -> dict:
    return {"attachments": public_rows(attachment_store(session_id))}


@app.post("/sessions/{session_id}/attachments")
async def upload_attachment(session_id: str, request: Request, name: str, submission_id: str, id: str, kind: str | None = None) -> dict:
    store = attachment_store(session_id)
    await attachments_editable(session_id)
    if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
        raise HTTPException(415, "Gửi bytes của file với Content-Type application/octet-stream.")
    data = bytearray()
    async with LOCKS[session_id]:
        await attachments_editable(session_id)
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_FILE_BYTES:
                raise HTTPException(413, "Mỗi file tối đa 25 MB.")
            data.extend(chunk)
        try:
            await asyncio.to_thread(store.add, name, bytes(data), kind, submission_id=submission_id, id_=id)
        except (ValueError, FileNotFoundError) as e:
            raise HTTPException(422, str(e)) from None
    return {"uploaded": id}


@app.patch("/sessions/{session_id}/attachments/{attachment_id}")
async def change_attachment(session_id: str, attachment_id: str, body: dict) -> dict:
    store = attachment_store(session_id)
    await attachments_editable(session_id)
    async with LOCKS[session_id]:
        await attachments_editable(session_id)
        try:
            store.change_role(attachment_id, str(body.get("kind", "")))
        except FileNotFoundError as e:
            raise HTTPException(404, str(e)) from None
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
    return {"attachments": public_rows(store)}


@app.delete("/sessions/{session_id}/attachments/{attachment_id}")
async def remove_attachment(session_id: str, attachment_id: str) -> dict:
    store = attachment_store(session_id)
    await attachments_editable(session_id, deleting=True)
    async with LOCKS[session_id]:
        await attachments_editable(session_id, deleting=True)
        try:
            store.remove(attachment_id)
        except FileNotFoundError as e:
            raise HTTPException(404, str(e)) from None
    return {"attachments": public_rows(store)}


@app.get("/sessions/{session_id}/attachments/{attachment_id}")
def attachment_file(session_id: str, attachment_id: str, request: Request):
    from urllib.parse import quote
    store = attachment_store(session_id)
    try:
        row = store.get(attachment_id)
        data = store.data(row)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from None
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store", "Accept-Ranges": "bytes",
               "Content-Disposition": ("attachment" if row.kind == "document" else "inline") + "; filename*=UTF-8''" + quote(row.name)}
    if row.mime == "image/svg+xml":
        headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    status = 200
    if range_ := request.headers.get("range"):
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_)
        if not match or not any(match.groups()):
            return Response(status_code=416, headers={"Content-Range": f"bytes */{len(data)}"})
        lo, hi = match.groups()
        start = int(lo) if lo else max(0, len(data) - int(hi))
        end = min(int(hi), len(data)-1) if lo and hi else len(data)-1
        if start > end or start >= len(data):
            return Response(status_code=416, headers={"Content-Range": f"bytes */{len(data)}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{len(data)}"
        data, status = data[start:end+1], 206
    return Response(data, status_code=status, media_type=row.mime, headers=headers)


LOCKS: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
# One connection at a time opens a session (apart from LOCKS, which a running build holds for minutes).
OPENING: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


async def broadcast(session_id: str, message: dict) -> None:
    for client in list(CLIENTS[session_id]):
        with contextlib.suppress(Exception):
            await client.send_json(message)


async def resume(session_id: str, value) -> dict:
    """Resume the pipeline with an answer and stream build progress to every tab of the session.
    Clone sessions are written to Supabase as they go (clone/history.py; no-op without its settings)."""
    async def progress(snap: dict) -> None:
        await history.record_snapshot(snap)  # every step's notice, also the passes that do not stream
        # Long-running build work streams; so does Clone's reading (B1-B6 run by themselves, one pass per step),
        # so the Studio shows what Chroma is doing at each step instead of a silent wait.
        p = snap["pipeline"]
        if p.step in BUILD_STEPS or p.mode is BuildMode.CLONE:
            await broadcast(session_id, to_message(snap))

    async with LOCKS[session_id]:
        await history.record_answer((await runner.snapshot(session_id))["pipeline"], value)
        RUNNING.add(session_id)
        try:
            snap = await runner.answer(session_id, value, on_progress=progress)
        finally:
            RUNNING.discard(session_id)
    await history.record_snapshot(snap)
    await broadcast(session_id, to_message(snap))
    await announce_page(session_id, snap)
    return snap



async def restore_clone(session_id: str) -> None:
    """After a backend restart, a Clone session saved in Supabase continues where it was (a build that was
    running goes back to the plan approval: its dev server and browser are gone)."""
    if not history.enabled or not uploads.SAFE_SESSION.match(session_id):
        return
    snap = await runner.snapshot(session_id)  # loads the thread's graph state from Supabase when memory lacks it
    p_now = snap["pipeline"]
    if p_now is not None and not (p_now.step in BUILD_STEPS and snap["question"] is None and snap["finished"] is False
                                  and session_id not in RUNNING):
        return  # resumed exactly where it was (a question waits), or still running in this process
    saved = p_now.model_dump(mode="json") if p_now is not None else await history.state(session_id)
    if not saved:
        return
    try:
        p = resumable(saved)  # a build cut off by the restart goes back to the plan approval
        async with LOCKS[session_id]:
            await (await runner.graph()).ainvoke({"pipeline": p}, runner._config(session_id))
        await history.add_event(session_id, "restored", p.step.value, {"step": p.step.value})
    except Exception as e:  # noqa: BLE001 — a bad saved state must not lock the user out: start fresh
        log.warning("could not restore clone session %s: %s", session_id, e)


@app.get("/clone/sessions")
async def clone_sessions() -> dict:
    """Saved Clone sessions (newest first) for the Studio's history list."""
    return {"enabled": history.enabled, "sessions": await history.sessions()}


@app.get("/clone/sessions/{session_id}/messages")
async def clone_messages(session_id: str) -> dict:
    """The saved conversation of one Clone session (to redraw the Studio thread after a reload)."""
    if not uploads.SAFE_SESSION.match(session_id):
        raise HTTPException(status_code=404, detail="Không có phiên này.")
    return {"messages": await history.messages(session_id)}



class Transcripts(dict):
    """Creative-mode chat per session, saved next to the session's workspace (survives a restart)."""

    def __missing__(self, session_id: str) -> list[dict]:
        path = self.path(session_id)
        try:
            history = json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else []
        except (OSError, ValueError):
            history = []
        self[session_id] = history
        return history

    @staticmethod
    def path(session_id: str) -> Path | None:
        return WORKSPACES / session_id / "chat.json" if uploads.SAFE_SESSION.match(session_id) and runner.db_path else None

    def save(self, session_id: str) -> None:
        if path := self.path(session_id):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self[session_id], ensure_ascii=False), encoding="utf-8")


CHATS = Transcripts()


def design_summary(p) -> str:
    summary = ""
    if p.design_md and "## 2." in p.design_md:
        summary = p.design_md[: p.design_md.index("## 2.")]
    if p.mode is BuildMode.CREATIVE and (d := p.creative_direction) and d.get("page") == p.selected_page:
        direction = (f"Hướng đề xuất hiện tại (nguồn {d['source']}): {d['concept']}\n"
                     f"Phân cấp: {d['hierarchy']}\nLuồng section: "
                     + " → ".join(f"{s['id']} ({s['structure']})" for s in d["sections"]))
        # LLMChat bounds this context at 2500 chars; reserve room for the current direction.
        summary = summary[:700] + "\n\n" + direction
    if p.attachments:
        files = "; ".join(f"{r['name'][:80]} ({r['kind']})" for r in p.attachments)
        summary = ("File đã upload và lưu trong phiên: " + files[:800]
                   + ". Ảnh/logo/video được dùng khi build; đây chỉ là metadata, chưa phân tích hình/video. "
                   "TXT/MD/CSV/JSON dùng làm nội dung tham khảo; PDF chỉ lưu kèm, chưa đọc nội dung.\n" + summary)
    return summary


async def chat(session_id: str, ws: WebSocket, text: str, web: bool = False) -> None:
    """Creative mode: one free message -> answer / ask / revise (see agents/chat.py).
    With `web` (composer: “Tìm kiếm trên mạng”) it is a question answered from the web instead."""
    text = (text or "").strip()
    if not text:
        return
    snap = await runner.snapshot(session_id)
    p = snap["pipeline"]
    if p.mode is BuildMode.CLONE:
        await ws.send_json({"type": "error", "message": "Clone mode dùng biểu mẫu link + mô tả; chat dành cho Creative mode."})
        return
    if web:
        await web_chat(session_id, ws, p, snap["question"], text)
        return
    p = p.model_copy(deep=True)
    apply_to_state(p, WORKSPACES)
    history = CHATS[session_id]
    history.append({"role": "user", "text": text})
    await broadcast(session_id, {"type": "chat", "role": "user", "text": text})
    turn = await asyncio.to_thread(chat_agent.respond, p.step.value, snap["question"],
                                   p.pillars.model_dump(), design_summary(p), history, text)
    if turn.reply:
        history.append({"role": "assistant", "text": turn.reply})
        await broadcast(session_id, {"type": "chat", "role": "assistant", "text": turn.reply, "intent": turn.intent})
    del history[:-40]
    CHATS.save(session_id)
    if turn.intent in ("answer", "revise"):
        await resume(session_id, turn.answer)


async def web_chat(session_id: str, ws: WebSocket, p, question: dict | None, text: str) -> None:
    """A question answered from the web with its sources. Never resumes the graph: the pending
    question, the gates and the plan stay exactly as they were (agents/web_search.py)."""
    if photo_search.wants_photos(text) and DEPS.photo_bot is not None:
        await photo_chat(session_id, p, text)
        return
    if web_search is None:
        await ws.send_json({"type": "error", "message": "Tìm kiếm trên mạng cần một model qua OpenRouter trong backend/.env."})
        return
    history = CHATS[session_id]
    history.append({"role": "user", "text": text})
    await broadcast(session_id, {"type": "chat", "role": "user", "text": text, "web": True})
    context = {"buoc": p.step.value, "cau_hoi_dang_cho": (question or {}).get("text"), "hoi_thoai_gan_day": history[-6:-1]}
    try:
        result = await asyncio.to_thread(web_search.answer, text, context)
    except LLMError as e:
        log.warning("web search failed: %s", e)
        await ws.send_json({"type": "error", "message": "Chưa tìm kiếm trên mạng được lúc này."})
        return
    history.append({"role": "assistant", "text": result.reply})
    del history[:-40]
    await broadcast(session_id, {"type": "chat", "role": "assistant", "text": result.reply, "intent": "ask", "web": True,
                                 "sources": [s.model_dump() for s in result.sources]})


async def photo_chat(session_id: str, p, text: str) -> None:
    """Photos searched on the web for what the user asked, shown in the chat to pick from (developer/photo_search.py)."""
    history = CHATS[session_id]
    history.append({"role": "user", "text": text, "web": True})
    await broadcast(session_id, {"type": "chat", "role": "user", "text": text, "web": True})
    found, why = await asyncio.to_thread(photo_search.find, DEPS.photo_bot, p, text)
    reply = (f"Mình tìm được {len(found)} ảnh có giấy phép dùng cho web. Chọn ảnh bạn thích rồi bấm “Dùng cho trang”: "
             "ảnh được dùng ở lần dựng hoặc tinh chỉnh tiếp theo." if found else f"Chưa có ảnh phù hợp: {why}. Bạn thử tả cụ thể hơn, ví dụ “ảnh hạt cà phê rang trên nền sáng”.")
    history.append({"role": "assistant", "text": reply, "photos": found})
    del history[:-40]
    CHATS.save(session_id)
    await broadcast(session_id, {"type": "chat", "role": "assistant", "text": reply, "intent": "ask", "web": True, "photos": found,
                                 "picked": [x["url"] for x in photo_search.PhotoPicks(WORKSPACES, session_id).list()]})


async def pick_photos(session_id: str, urls: list) -> None:
    """The photos the user chose among those shown in this session's chat; anything else is ignored."""
    shown = {x["url"]: x for line in CHATS[session_id] for x in line.get("photos") or []}
    rows = photo_search.PhotoPicks(WORKSPACES, session_id).save([shown[u] for u in urls if isinstance(u, str) and u in shown])
    snap = await runner.snapshot(session_id)
    later = "ở lần dựng tiếp theo" if snap["pipeline"].step.value in ("B1", "B2", "B3", "B4", "B5", "B6", "B7") or not snap["pipeline"].preview_url \
        else "khi bạn bấm Tinh chỉnh trang này và gửi góp ý (ví dụ “dùng ảnh đã chọn”)"
    text = f"Đã lưu {len(rows)} ảnh bạn chọn; trang dùng chúng {later}." if rows else "Đã bỏ chọn ảnh; trang dùng ảnh tự tìm như trước."
    CHATS[session_id].append({"role": "assistant", "text": text})
    CHATS.save(session_id)
    await broadcast(session_id, {"type": "chat", "role": "assistant", "text": text, "picked": [x["url"] for x in rows]})


async def browser_choice(session_id: str, value: dict) -> None:
    """B12 button clicked inside the handed-over browser window."""
    snap = await runner.snapshot(session_id)
    question = snap["question"] or {}
    if question.get("kind") != "handover":
        return
    if value.get("action") == "refine" and not str(value.get("feedback") or "").strip():
        await broadcast(session_id, {**to_message(snap),
                                     "notice": "Bạn ghi điều muốn tinh chỉnh vào ô góp ý rồi gửi."})
        return
    try:
        await resume(session_id, value)
    except Exception as e:
        log.exception("browser choice failed")
        await broadcast(session_id, {"type": "error", "message": f"Lỗi hệ thống: {e}"})


async def restore(session_id: str, snap: dict) -> None:
    """First connection after a backend restart: an interrupted build carries on, and a handed-over
    page gets its dev server and browser window back."""
    if await runner.interrupted(session_id):
        asyncio.get_running_loop().create_task(_continue(session_id))
        return
    p = snap["pipeline"]
    question = snap["question"] or {}
    if build and p and question.get("kind") == "handover" and p.preview_url and not build.has_session(session_id):
        asyncio.get_running_loop().create_task(_reopen(session_id))


async def _continue(session_id: str) -> None:
    async def progress(snap: dict) -> None:
        await broadcast(session_id, to_message(snap))
    try:
        async with LOCKS[session_id]:
            snap = await runner.continue_run(session_id, on_progress=progress)
        await broadcast(session_id, to_message(snap))
    except Exception as e:
        log.exception("resuming %s failed", session_id)
        await broadcast(session_id, {"type": "error", "message": f"Không tiếp tục được phiên sau khi khởi động lại: {e}"})


async def _reopen(session_id: str) -> None:
    async with LOCKS[session_id]:
        snap = await runner.snapshot(session_id)
        p = snap["pipeline"]
        if build.has_session(session_id) or not p or not p.preview_url:
            return
        try:
            url = await build.reopen(session_id, p.preview_url, handover_options(p))
        except Exception as e:  # noqa: BLE001 — the documents and code are still on disk
            log.warning("reopen %s failed: %s", session_id, e)
            await broadcast(session_id, {**to_message(snap), "notice": f"Chưa mở lại được trang đã dựng: {str(e)[:120]}"})
            return
    if url:
        note = "Đã mở lại trang đã dựng sau khi máy chủ khởi động lại" + (f" · địa chỉ mới {url}" if url != p.preview_url else "") + "."
        await broadcast(session_id, {**to_message(snap), "notice": note})


if build:
    build.on_choice = browser_choice


SUBMISSIONS_IN_FLIGHT: set[tuple[str, str]] = set()


async def handle_payload(session_id: str, ws: WebSocket, payload: dict) -> None:
    """What one message does: the same whether it was stored first (Supabase) or came straight over the socket."""
    kind = payload.get("type")
    if kind in ("creative_prompt", "clone_source"):
        snap = await runner.snapshot(session_id)
        if (snap.get("question") or {}).get("kind") == "mode":
            await resume(session_id, "creative" if kind == "creative_prompt" else "clone")
    if kind in ("creative_prompt", "chat"):
        await chat(session_id, ws, str(payload.get("text") or ""), web=payload.get("web") is True)
    elif kind == "photos":
        await pick_photos(session_id, list(payload.get("urls") or [])[:20])
    elif kind in ("clone_source", "answer"):
        await resume(session_id, payload.get("value"))
    else:
        await broadcast(session_id, to_message(await runner.snapshot(session_id)))


async def deliver_submission(session_id: str, ws: WebSocket, mid: str) -> None:
    validate_submission_id(mid)
    repo = attachment_store(session_id).repo
    row = await asyncio.to_thread(repo.submission, session_id, mid)
    if row['status'] == 'uploading':
        raise ValueError("Lần gửi chưa lưu đủ file. Bạn gửi lại bản nháp nhé.")
    claimed = await asyncio.to_thread(repo.claim, session_id, mid)
    # A receipt confirms a durable database message, not completion of an AI/build job.
    with contextlib.suppress(WebSocketDisconnect, RuntimeError):
        await ws.send_json({"type": "submission_ack", "id": mid, "status": "processing" if claimed else row['status']})
    if not claimed:
        if row['status'] == 'processing' and (session_id, mid) not in SUBMISSIONS_IN_FLIGHT:
            await ws.send_json({"type": "error", "message": "Tin nhắn và file đã lưu, nhưng lượt xử lý trước bị gián đoạn. Bạn kiểm tra bước hiện tại trước khi gửi lại."})
        elif row['status'] == 'error':
            await ws.send_json({"type": "error", "message": row.get('error') or "Tin nhắn đã lưu nhưng xử lý bị lỗi."})
        else:
            await ws.send_json(to_message(await runner.snapshot(session_id)))
        return
    SUBMISSIONS_IN_FLIGHT.add((session_id, mid))
    payload = row['payload']
    try:
        await handle_payload(session_id, ws, payload)
        await asyncio.to_thread(repo.finish, session_id, mid)
    except Exception as e:
        await asyncio.to_thread(repo.finish, session_id, mid, str(e)[:400])
        raise
    finally:
        SUBMISSIONS_IN_FLIGHT.discard((session_id, mid))


@app.websocket("/ws/session/{session_id}")
async def session_ws(ws: WebSocket, session_id: str) -> None:
    await ws.accept()
    CLIENTS[session_id].add(ws)
    try:
        # A second socket for the same new session (React's dev double mount, a quick reload) waits here: read
        # while the first is still starting it, the state has no question and nothing would ever update it.
        async with OPENING[session_id]:
            await restore_clone(session_id)
            snap = await runner.start(session_id)  # inside: the tab may close at once
        for line in CHATS[session_id]:  # a reopened tab or a restarted backend: the conversation so far
            await ws.send_json({"type": "chat", "role": line["role"], "text": line["text"], "replay": True,
                                **({"photos": line["photos"]} if line.get("photos") else {}), **({"web": True} if line.get("web") else {})})
        if picks := photo_search.PhotoPicks(WORKSPACES, session_id).list():
            await ws.send_json({"type": "chat", "role": "assistant", "text": "", "replay": True, "picked": [x["url"] for x in picks]})
        await ws.send_json(to_message(snap))
        await restore(session_id, snap)
        while True:
            msg = await ws.receive_json()
            if msg.get("type") not in ("answer", "chat", "submission", "creative_prompt", "clone_source", "photos"):
                await ws.send_json({"type": "error", "message": f"Unknown message type {msg.get('type')!r}"})
                continue
            try:
                if msg["type"] == "submission":
                    await deliver_submission(session_id, ws, str(msg.get("id", "")))
                else:
                    await handle_payload(session_id, ws, msg)
            except GateError as e:
                await ws.send_json({"type": "error", "message": str(e)})
            except Exception as e:  # keep the socket alive; surface the problem
                log.exception("pipeline error")
                await ws.send_json({"type": "error", "message": f"Lỗi hệ thống: {e}"})
    except WebSocketDisconnect:
        return
    finally:
        CLIENTS[session_id].discard(ws)
