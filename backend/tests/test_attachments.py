"""Real file transport, validation, plan gates and both modes' generated assets."""
import asyncio
import base64
import io
import os
import zipfile
import uuid

import pytest
from fastapi.testclient import TestClient

from chromaswarm.attachments import AttachmentStore, MAX_FILE_BYTES, apply_to_state, validate_file
from chromaswarm.agents.planner import page_sections
from chromaswarm.developer.content import build_copy
from chromaswarm.developer.nextjs import render_section
from chromaswarm.developer.template import template_zip
from chromaswarm.state_machine.graph import Deps, PipelineRunner
from chromaswarm.state_machine.pipeline_state import PipelineState, Step
from test_build import FakeBuild, HAPPY, drive
from test_clone import fake_reader

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j2ioAAAAASUVORK5CYII=")
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="40"><rect width="120" height="40" fill="#253a31"/></svg>'
# Transport fixture, not a playable movie. Playback is the browser's native video element.
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 80


@pytest.fixture
def client(tmp_path, monkeypatch):
    from chromaswarm import main
    monkeypatch.setattr(main, "WORKSPACES", tmp_path)
    monkeypatch.setattr(main, "runner", PipelineRunner(Deps(artifacts_root=tmp_path)))
    with TestClient(main.app) as c:
        yield c


def upload(client, name="product.png", data=PNG, session="assets-test", content_type="application/octet-stream"):
    mid, fid = uuid.uuid4().hex, uuid.uuid4().hex
    base = f"/sessions/{session}"
    started = client.post(f"{base}/submissions", json={"id": mid, "file_ids": [fid], "payload": {"type": "attachments"}})
    if started.status_code != 200:
        return started
    uploaded = client.post(f"{base}/attachments", params={"name": name, "id": fid, "submission_id": mid},
                           content=data, headers={"Content-Type": content_type})
    if uploaded.status_code != 200:
        return uploaded
    return client.post(f"{base}/submissions/{mid}/commit")


def test_upload_preview_roles_reload_and_remove(client, tmp_path):
    response = upload(client)
    assert response.status_code == 200
    row = response.json()["attachments"][0]
    assert row["kind"] == "image" and "text" not in row and "filename" not in row
    assert AttachmentStore(tmp_path, "assets-test").list()[0].name == "product.png"
    url = f"/sessions/assets-test/attachments/{row['id']}"
    preview = client.get(url)
    assert preview.content == PNG and preview.headers["content-type"] == "image/png"
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert client.patch(url, json={"kind": "logo"}).json()["attachments"][0]["kind"] == "logo"
    assert client.get("/sessions/assets-test/attachments").json()["attachments"][0]["kind"] == "logo"
    assert client.delete(url).json()["attachments"] == []
    assert client.get(url).status_code == 404


def test_video_range_requests_and_pdf_download(client):
    row = upload(client, "intro.mp4", MP4).json()["attachments"][0]
    response = client.get(f"/sessions/assets-test/attachments/{row['id']}", headers={"Range": "bytes=0-15"})
    assert response.status_code == 206 and response.content == MP4[:16]
    assert response.headers["content-type"] == "video/mp4"
    row = upload(client, "brief.pdf", b"%PDF-1.7\nfixture").json()["attachments"][-1]
    response = client.get(f"/sessions/assets-test/attachments/{row['id']}")
    assert response.headers["content-disposition"].startswith("attachment;")


@pytest.mark.parametrize("name,data", [
    ("../logo.png", PNG), ("bad.exe", PNG), ("fake.png", b"<script>bad</script>"),
    ("fake.mp4", PNG), ("fake.pdf", PNG), ("empty.png", b""),
    ("bad.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'),
    ("bad.svg", b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>'),
    ("bad.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><use href="https://evil.test/x"/></svg>'),
    ("bad.svg", b'<svg xmlns="http://www.w3.org/2000/svg" xml:base="https://evil.test/"><use href="#icon"/></svg>'),
    ("bad.svg", b'<!DOCTYPE svg [<!ENTITY a "x">]><svg/>'),
])
def test_rejects_unsupported_or_masquerading_files(client, name, data):
    assert upload(client, name, data).status_code == 422


def test_limits_and_session_isolation(client, monkeypatch):
    import chromaswarm.attachments as module
    assert upload(client, "product.png", PNG, session="other-session").status_code == 200
    assert client.get("/sessions/assets-test/attachments").json()["attachments"] == []
    monkeypatch.setattr(module, "MAX_FILES", 1)
    assert upload(client).status_code == 200
    assert upload(client, "second.png").status_code == 422
    with pytest.raises(ValueError):
        validate_file("large.png", PNG + b"x" * MAX_FILE_BYTES)
    assert upload(client, "a.png", PNG, content_type="text/plain").status_code == 415


def test_uploads_do_not_write_originals_or_manifests_to_disk(tmp_path):
    store = AttachmentStore(tmp_path, "safe")
    row = store.add("product.png", PNG)
    assert store.data(row) == PNG
    assert list(tmp_path.iterdir()) == []
    (tmp_path / "unsafe").symlink_to(tmp_path / "outside", target_is_directory=True)
    with pytest.raises(ValueError):
        AttachmentStore(tmp_path, "unsafe")


def test_text_is_bounded_and_removed_from_state_when_attachment_removed(tmp_path):
    store = AttachmentStore(tmp_path, "text")
    row = store.add("brief.md", ("Nến thơm thủ công. " * 2000).encode())
    p = PipelineState(session_id="text")
    apply_to_state(p, tmp_path)
    assert row.text_truncated and len(p.assets[0].path_or_text) == 16000
    assert "text" not in p.attachments[0]
    assert p.assets[0].upload_id == row.id
    store.remove(row.id)
    apply_to_state(p, tmp_path)
    assert not p.assets and not p.attachments


def test_chat_context_reports_uploaded_files_without_claiming_vision(tmp_path):
    from chromaswarm.main import design_summary
    store = AttachmentStore(tmp_path, "chat-assets")
    store.add("logo.svg", SVG)
    store.add("brief.pdf", b"%PDF-1.7\nfixture")
    p = PipelineState(session_id="chat-assets")
    apply_to_state(p, tmp_path)
    summary = design_summary(p)
    assert "logo.svg (logo)" in summary and "brief.pdf (document)" in summary
    assert "chưa phân tích hình/video" in summary and "PDF chỉ lưu kèm" in summary


@pytest.mark.parametrize("mode", ["creative", "clone"])
def test_files_reach_both_modes_and_generated_components(tmp_path, mode):
    sid = f"with-{mode}"
    store = AttachmentStore(tmp_path, sid)
    logo = store.add("logo.svg", SVG)
    photo = store.add("product.png", PNG)
    movie = store.add("intro.mp4", MP4)
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader()))

    async def go():
        if mode == "creative":
            return await drive(runner, sid, HAPPY)
        await runner.start(sid)
        await runner.answer(sid, "clone")
        return await runner.answer(sid, {"url": "https://gom-moc.vn"})

    snap = asyncio.run(go())
    p = snap["pipeline"]
    assert p.step is Step.B7_APPROVAL and len(p.attachments) == 3
    copy = build_copy(p)
    assert copy.images == [photo.public_path] and copy.logo == logo.public_path
    assert copy.videos == [movie.public_path]
    sections = page_sections(p)
    assert any(s.id == "uploaded-videos" for s in sections)
    header = render_section(next(s for s in sections if s.id == "site-header"), copy).content
    assert '<img className="brand-logo"' in header and logo.public_path in header
    videos = render_section(next(s for s in sections if s.id == "uploaded-videos"), copy).content
    assert "controls playsInline" in videos and movie.public_path in videos
    assert "File đã tải lên" in p.product_md


def test_upload_after_plan_requires_reapproval_and_changes_build_copy(tmp_path):
    fake = FakeBuild()
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, build=fake))

    async def go():
        await drive(runner, "late", HAPPY)
        row = AttachmentStore(tmp_path, "late").add("product.png", PNG)
        changed = await runner.answer("late", {"approve": True})
        assert changed["pipeline"].step is Step.B7_APPROVAL and not changed["pipeline"].plan_approved
        assert not fake.log
        assert build_copy(changed["pipeline"]).images == [row.public_path]
        return await runner.answer("late", {"approve": True})

    assert asyncio.run(go())["pipeline"].step is Step.B12_HANDOVER


def test_clone_content_answer_is_preserved_when_files_commit_while_question_waits(tmp_path):
    async def reader(url, owned):
        result = await fake_reader()(url, owned)
        return result.model_copy(update={"media_share": 0.6})
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=reader))
    async def go():
        await runner.start('late-clone-files')
        await runner.answer('late-clone-files', 'clone')
        waiting = await runner.answer('late-clone-files', {'url': 'https://gom-moc.vn'})
        assert waiting['question']['kind'] == 'clone_content'
        AttachmentStore(tmp_path, 'late-clone-files').add('product.png', PNG)
        return await runner.answer('late-clone-files', {'images': [], 'texts': {'name': 'Logo Demo', 'headline': 'Nội dung gửi cùng ảnh'}})
    p = asyncio.run(go())['pipeline']
    assert p.step is Step.B7_APPROVAL
    assert p.clone.user_texts['headline'] == 'Nội dung gửi cùng ảnh'
    assert build_copy(p).images[0].startswith('/media/')


def test_upload_is_blocked_during_a_build(client, monkeypatch):
    from chromaswarm import main
    main.RUNNING.add("assets-test")
    try:
        assert upload(client).status_code == 409
    finally:
        main.RUNNING.discard("assets-test")


@pytest.mark.parametrize("mode", ["creative", "clone"])
def test_delete_after_handover_and_protect_active_build(client, monkeypatch, isolated_attachment_repository, mode):
    from chromaswarm import main
    row = upload(client).json()["attachments"][0]
    url = f"/sessions/assets-test/attachments/{row['id']}"
    p = PipelineState(session_id="assets-test", mode=mode)

    async def snapshot(_session):
        return {"pipeline": p}

    monkeypatch.setattr(main.runner, "snapshot", snapshot)
    main.RUNNING.add("assets-test")
    try:
        assert client.delete(url).status_code == 409
        assert client.get(url).content == PNG
    finally:
        main.RUNNING.discard("assets-test")
    p.step = Step.B8_DESIGN
    assert client.delete(url).status_code == 409
    p.step = Step.B12_HANDOVER
    p.handover_closed = True
    assert client.delete(url).json() == {"attachments": []}
    assert client.get(url).status_code == 404
    assert not isolated_attachment_repository.files and not isolated_attachment_repository.blobs


def test_staging_commit_and_retry_are_atomic_and_idempotent(client, tmp_path):
    base = '/sessions/atomic'
    mid, fid = uuid.uuid4().hex, uuid.uuid4().hex
    body = {'id': mid, 'file_ids': [fid], 'payload': {'type': 'chat', 'text': 'Dùng logo này'}}
    assert client.post(base + '/submissions', json=body).status_code == 200
    assert client.post(base + f'/submissions/{mid}/commit').status_code == 422
    for _ in range(2):
        assert client.post(base + '/attachments', params={'name': 'logo.svg', 'submission_id': mid, 'id': fid},
                           content=SVG, headers={'Content-Type': 'application/octet-stream'}).status_code == 200
    assert client.get(base + '/attachments').json()['attachments'] == []
    assert client.get(base + f'/attachments/{fid}').status_code == 404
    p = PipelineState(session_id='atomic')
    apply_to_state(p, tmp_path)
    assert not p.attachments
    for _ in range(2):
        committed = client.post(base + f'/submissions/{mid}/commit')
        assert committed.status_code == 200 and len(committed.json()['attachments']) == 1
    assert client.get(base + f'/submissions/{mid}').json()['submission']['payload'] == body['payload']
    assert client.post(base + '/submissions', json={**body, 'payload': {'type': 'attachments'}}).status_code == 409
    assert client.get(f'/sessions/another/attachments/{fid}').status_code == 404
    assert list(tmp_path.iterdir()) == []


def test_abandon_failed_send_removes_partial_files(client):
    mid, fid = uuid.uuid4().hex, uuid.uuid4().hex
    base = '/sessions/partial'
    client.post(base + '/submissions', json={'id': mid, 'file_ids': [fid, uuid.uuid4().hex], 'payload': {'type': 'attachments'}})
    client.post(base + '/attachments', params={'name': 'product.png', 'submission_id': mid, 'id': fid},
                content=PNG, headers={'Content-Type': 'application/octet-stream'})
    assert client.post(base + f'/submissions/{mid}/commit').status_code == 422
    assert client.delete(base + f'/submissions/{mid}').status_code == 200
    assert client.get(base + f'/submissions/{mid}').status_code == 404
    assert upload(client, session='partial').status_code == 200


def test_storage_failure_never_falls_back_to_disk(client, tmp_path, monkeypatch):
    from chromaswarm import attachment_repository as module
    monkeypatch.setattr(module, '_repository', module.SupabaseAttachments(url='', key=''))
    assert upload(client).status_code == 503
    assert list(tmp_path.iterdir()) == []


def test_submission_dispatches_once_when_receipt_is_retried(client, monkeypatch):
    from chromaswarm import main
    calls = []
    async def fake_chat(sid, ws, text, web=False):
        calls.append(text)
        assert web is False  # a plain chat submission is never a web search
        await ws.send_json({'type': 'chat', 'role': 'assistant', 'text': 'Đã nhận'})
    monkeypatch.setattr(main, 'chat', fake_chat)
    base, mid = '/sessions/dispatch', uuid.uuid4().hex
    client.post(base + '/submissions', json={'id': mid, 'file_ids': [], 'payload': {'type': 'chat', 'text': 'hello'}})
    client.post(base + f'/submissions/{mid}/commit')
    with client.websocket_connect('/ws/session/dispatch') as ws:
        ws.receive_json()
        ws.send_json({'type': 'submission', 'id': mid})
        assert ws.receive_json()['type'] == 'submission_ack'
        assert ws.receive_json()['text'] == 'Đã nhận'
        ws.send_json({'type': 'submission', 'id': mid})
        assert ws.receive_json()['type'] == 'submission_ack'
        assert ws.receive_json()['type'] == 'state'
    assert calls == ['hello']


@pytest.mark.skipif(os.environ.get("CHROMASWARM_E2E") != "1", reason="real Next.js app; CHROMASWARM_E2E=1")
def test_real_app_serves_uploaded_logo_photo_and_playable_video_and_exports_them(tmp_path):
    from chromaswarm.build.runtime import LocalBuildRuntime
    from chromaswarm.agents.planner import design_inputs
    from chromaswarm.engines.design_spec import build_design_spec, render_tokens_css
    from test_creative_direction import state
    store = AttachmentStore(tmp_path, "export")
    logo = store.add("logo.svg", SVG)
    photo = store.add("product.png", PNG)
    runtime = LocalBuildRuntime(tmp_path, headed=False, motion=False)
    p = state().model_copy(update={"session_id": "export"})
    apply_to_state(p, tmp_path)
    spec = build_design_spec(design_inputs(p, "Test assets"))

    async def go():
        try:
            await runtime.install_design_system("export", render_tokens_css(spec))
            await runtime.start_app("export", "Test assets", spec, photos=build_copy(p).images)
            page = runtime._s("export").page
            # A tiny original movie made locally, so no personal video or remote fixture is needed.
            movie_bytes = await page.evaluate("""async () => {
              const canvas = document.createElement('canvas'); canvas.width = 64; canvas.height = 64;
              const ctx = canvas.getContext('2d'); ctx.fillStyle = '#253a31'; ctx.fillRect(0,0,64,64);
              const stream = canvas.captureStream(10); const chunks = [];
              const recorder = new MediaRecorder(stream, {mimeType:'video/webm;codecs=vp8'});
              return await new Promise(resolve => {
                recorder.ondataavailable = e => chunks.push(e.data);
                recorder.onstop = async () => { stream.getTracks().forEach(t => t.stop());
                  resolve(Array.from(new Uint8Array(await new Blob(chunks).arrayBuffer()))); };
                recorder.start(); setTimeout(() => recorder.stop(), 500);
              });
            }""")
            video = store.add("intro.webm", bytes(movie_bytes))
            apply_to_state(p, tmp_path)
            copy = build_copy(p)
            # Re-opening the same app copies the newly attached video through the real runtime path.
            await runtime.start_app("export", "Test assets", spec, photos=copy.images)
            chosen = [s for s in page_sections(p) if s.id in {"site-header", "hero", "uploaded-videos", "site-footer"}]
            for i in range(len(chosen)):
                await runtime.write_section("export", chosen[:i+1], copy)
            await page.reload(wait_until="networkidle")
            await page.locator('video').wait_for(state="visible", timeout=30000)
            await page.wait_for_function("document.querySelector('video')?.readyState >= 2", timeout=30000)
            assert await page.locator('video').evaluate("v => v.duration > 0 && v.controls && v.currentSrc.includes('/media/')")
            assert await page.locator('img.brand-logo').count() == 2
            assert await page.locator('img.brand-logo').first.get_attribute('src') == logo.public_path
            assert await page.locator('[data-swarm-section="hero"] img').first.get_attribute('src') == photo.public_path
            response = await page.request.get(runtime._s("export").base_url.rstrip('/') + video.public_path,
                                              headers={"Range": "bytes=0-15"})
            assert response.status == 206 and len(await response.body()) == 16
            return template_zip(runtime._s("export").workspace.root), video
        finally:
            await runtime.close_all()

    data, video = asyncio.run(go())
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.read(f"trang-web/public/media/{logo.filename}").startswith(b"<?xml")
        assert z.read(f"trang-web/public/media/{photo.filename}") == PNG
        assert z.read(f"trang-web/public/media/{video.filename}") == store.data(video)
