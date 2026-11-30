"""Real Studio + Chromium + IndexedDB + FastAPI; database test double, no paid model.

Run Studio on :3000, then CHROMASWARM_E2E=1 pytest tests/test_attachment_drafts_e2e.py.
Only HTTP/WS transport is intercepted to isolate the test from the user's live Supabase/session.
"""
import json
import os
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from chromaswarm import main
from chromaswarm.state_machine.graph import Deps, PipelineRunner
from test_attachments import SVG

pytestmark = pytest.mark.skipif(os.environ.get('CHROMASWARM_E2E') != '1', reason='real Studio/Chromium; CHROMASWARM_E2E=1')


@pytest.mark.parametrize('failure', ['partial-upload', 'lost-commit-response'])
def test_browser_draft_reload_and_retry_without_duplicates(tmp_path, monkeypatch, isolated_attachment_repository, failure):
    repo = isolated_attachment_repository
    monkeypatch.setattr(main, 'WORKSPACES', tmp_path)
    monkeypatch.setattr(main, 'runner', PipelineRunner(Deps(artifacts_root=tmp_path)))
    writes = []
    media_reads = []
    fault = {'enabled': True, 'uploads': 0}
    with TestClient(main.app) as client, sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={'width': 1440, 'height': 1100})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))

        def http(route):
            req = route.request
            path = urlsplit(req.url).path
            if req.method == 'OPTIONS':
                route.fulfill(status=204, headers={'Access-Control-Allow-Origin':'*', 'Access-Control-Allow-Headers':'*', 'Access-Control-Allow-Methods':'*'})
                return
            if path == '/clone/sessions':
                route.fulfill(json={'enabled': False, 'sessions': []}, headers={'Access-Control-Allow-Origin':'*'})
                return
            if not path.startswith('/sessions/'):
                route.fulfill(json={}, headers={'Access-Control-Allow-Origin':'*'})
                return
            if req.method != 'GET':
                writes.append((req.method, path))
            elif '/attachments/' in path:
                media_reads.append(path)
            if req.method == 'POST' and path.endswith('/attachments'):
                fault['uploads'] += 1
                if failure == 'partial-upload' and fault['enabled'] and fault['uploads'] == 2:
                    route.fulfill(status=503, json={'detail':'Storage tạm thời không kết nối'}, headers={'Access-Control-Allow-Origin':'*'})
                    return
            response = client.request(req.method, req.url.replace('http://localhost:8100', ''),
                                      content=req.post_data_buffer, headers={'Content-Type': req.headers.get('content-type', 'application/json')})
            if failure == 'lost-commit-response' and fault['enabled'] and path.endswith('/commit'):
                route.abort('connectionreset')
                return
            route.fulfill(status=response.status_code, body=response.content,
                          headers={**dict(response.headers), 'Access-Control-Allow-Origin':'*'})

        def websocket(ws):
            sid = ws.url.rsplit('/', 1)[-1]
            snap = client.portal.call(main.runner.start, sid)
            ws.send(json.dumps(main.to_message(snap)))
            def received(raw):
                message = json.loads(raw)
                class Sink:
                    def __init__(self): self.messages = []
                    async def send_json(self, m): self.messages.append(m)
                sink = Sink()
                main.CLIENTS[sid].add(sink)
                try:
                    client.portal.call(main.deliver_submission, sid, sink, message['id'])
                finally:
                    main.CLIENTS[sid].discard(sink)
                for m in sink.messages:
                    ws.send(json.dumps(m))
            ws.on_message(received)

        context.route('http://localhost:8100/**', http)
        context.route_web_socket('ws://localhost:8100/ws/session/**', websocket)
        page.goto('http://localhost:3000/')
        expect(page.get_by_role('button', name='Đính kèm file', exact=True)).to_be_enabled()
        page.locator('input[type=file]:enabled').first.set_input_files({'name':'demo-logo.svg','mimeType':'image/svg+xml','buffer':SVG})
        expect(page.get_by_text('bản nháp trên máy', exact=False).first).to_be_visible()
        page.get_by_role('textbox', name='Nhắn cho Chroma').fill('Nội dung đang soạn chưa gửi')
        # The visible persisted status appears only after the IDB transaction has completed.
        page.wait_for_function("""() => new Promise(resolve => { const r=indexedDB.open('chromaswarm-chat-drafts',1);
          r.onsuccess=()=>{const db=r.result; const q=db.transaction('drafts').objectStore('drafts').getAll();
          q.onsuccess=()=>{resolve(q.result.some(d=>d.text==='Nội dung đang soạn chưa gửi')); db.close();}}; })""")
        assert writes == [] and media_reads == [] and not repo.messages and not repo.files
        page.reload()
        expect(page.get_by_role('textbox', name='Nhắn cho Chroma')).to_have_value('Nội dung đang soạn chưa gửi')
        expect(page.get_by_role('link', name='demo-logo.svg')).to_be_visible()
        page.get_by_role('radio', name='Clone · từ trang có sẵn').click()
        page.locator('input[type=file]:enabled').first.set_input_files({'name':'demo-brief.txt','mimeType':'text/plain','buffer':b'Original synthetic fixture.'})
        expect(page.get_by_role('link', name='demo-brief.txt')).to_be_visible()
        assert writes == [] and media_reads == [] and not repo.messages
        page.get_by_role('radio', name='Creative · từ ý tưởng').click()
        page.get_by_role('textbox', name='Nhắn cho Chroma').fill('')
        page.get_by_role('button', name='Gửi', exact=True).click()
        failure_alert = page.get_by_role('alert').filter(has_text='Bản nháp chưa gửi')
        expect(failure_alert).to_be_visible(timeout=15000)
        assert len(repo.messages) == 1, {'alert':failure_alert.inner_text(), 'writes':writes}
        assert len(repo.list(next(iter(repo.messages))[0])) == (2 if failure == 'lost-commit-response' else 0)
        page.reload()
        expect(page.get_by_role('link', name='demo-logo.svg')).to_be_visible()
        expect(page.get_by_role('link', name='demo-brief.txt')).to_be_visible()
        fault['enabled'] = False
        page.get_by_role('button', name='Gửi', exact=True).click()
        expect(page.get_by_role('list', name='Hội thoại với Chroma').get_by_text('Gửi file đính kèm', exact=True)).to_be_visible(timeout=15000)
        expect(page.get_by_role('button', name='Gửi', exact=True)).to_be_disabled()
        sid = next(iter(repo.messages))[0]
        assert len(repo.messages) == 1 and len(repo.list(sid)) == 2 and len(repo.blobs) == 2
        assert next(iter(repo.messages.values()))['status'] == 'done'
        page.wait_for_function("""() => new Promise(resolve => { const r=indexedDB.open('chromaswarm-chat-drafts',1);
          r.onsuccess=()=>{const db=r.result; const q=db.transaction('drafts').objectStore('drafts').getAll();
          q.onsuccess=()=>{resolve(q.result.every(d=>!d.files.length&&!d.text&&!d.outbox)); db.close();}}; })""")
        page.set_viewport_size({'width':375,'height':900})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not list(tmp_path.rglob('attachments.json')) and not list(tmp_path.rglob('uploads'))
        assert not errors
        browser.close()
