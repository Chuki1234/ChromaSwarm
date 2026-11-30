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
from test_attachments import SVG, MP4

pytestmark = pytest.mark.skipif(os.environ.get('CHROMASWARM_E2E') != '1', reason='real Studio/Chromium; CHROMASWARM_E2E=1')


def hover_remove(page, name):
    card = page.get_by_role('list', name='Các file đã đính kèm').get_by_role('listitem').filter(
        has=page.get_by_role('link', name=name, exact=True))
    card.hover()
    button = page.get_by_role('button', name=f'Xóa file {name}', exact=True)
    expect(button).to_have_css('opacity', '1')
    box, target = card.bounding_box(), button.bounding_box()
    assert box and target
    assert abs(target['x'] + target['width'] - box['x'] - box['width']) <= 6
    assert 0 <= target['y'] - box['y'] <= 6
    return button


def check_attachment_menu(page):
    trigger = page.get_by_role('button', name='Thêm file và công cụ', exact=True)
    trigger.focus()
    trigger.press('Enter')
    menu = page.get_by_role('menu', name='Thêm file và công cụ')
    expect(menu).to_be_visible()
    expect(menu.get_by_role('menuitem')).to_have_count(3)
    expect(menu.get_by_role('menuitem', name='Thêm ảnh hoặc logo', exact=False)).to_be_focused()
    page.keyboard.press('ArrowDown')
    expect(menu.get_by_role('menuitem', name='Thêm video', exact=False)).to_be_focused()
    page.keyboard.press('Escape')
    expect(menu).to_have_count(0)
    expect(trigger).to_be_focused()


def choose_from_menu(page, action, fixture, extension):
    page.get_by_role('button', name='Thêm file và công cụ', exact=True).click()
    with page.expect_file_chooser() as chosen:
        page.get_by_role('menuitem', name=action, exact=False).click()
    assert chosen.value.is_multiple()
    assert extension in chosen.value.element.get_attribute('accept')
    chosen.value.set_files(fixture)
    expect(page.get_by_role('menu', name='Thêm file và công cụ')).to_have_count(0)


def screenshot_composer_menu(page, filename):
    menu = page.get_by_role('menu', name='Thêm file và công cụ')
    expect(menu).to_be_visible()
    expect(menu).to_have_css('opacity', '1')
    # Radix hides content outside its modal menu from the accessibility tree while open.
    form = page.locator('form[data-swarm-section="chat-bar"]:visible')
    box, popup = form.bounding_box(), menu.bounding_box()
    left = max(0, min(box['x'], popup['x']) - 8)
    top = max(0, min(box['y'], popup['y']) - 8)
    right = min(page.viewport_size['width'], max(box['x'] + box['width'], popup['x'] + popup['width']) + 8)
    bottom = min(page.viewport_size['height'], max(box['y'] + box['height'], popup['y'] + popup['height']) + 8)
    page.screenshot(path=str(filename), animations='disabled', clip={'x':left, 'y':top, 'width':right-left, 'height':bottom-top})


@pytest.mark.parametrize('failure', ['partial-upload', 'lost-commit-response'])
def test_browser_draft_reload_and_retry_without_duplicates(tmp_path, monkeypatch, isolated_attachment_repository, failure):
    repo = isolated_attachment_repository
    monkeypatch.setattr(main, 'WORKSPACES', tmp_path)
    monkeypatch.setattr(main, 'runner', PipelineRunner(Deps(artifacts_root=tmp_path)))
    writes = []
    media_reads = []
    fault = {'enabled': True, 'uploads': 0}
    sockets = []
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
            if req.method == 'DELETE' and '/attachments/' in path and fault.get('delete'):
                route.fulfill(status=503, json={'detail':'Không kết nối được để xóa file'}, headers={'Access-Control-Allow-Origin':'*'})
                return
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
            sockets.append(ws)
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
        expect(page.get_by_role('button', name='Thêm file và công cụ', exact=True)).to_be_enabled()
        for width in [320, 768, 1024, 1440]:
            page.set_viewport_size({'width':width, 'height':1100})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        check_attachment_menu(page)
        choose_from_menu(page, 'Thêm tài liệu', {'name':'discard-creative.txt','mimeType':'text/plain','buffer':b'Delete this draft.'}, '.txt')
        # Running AI/build work must never lock deletion of a browser-only draft.
        sid = sockets[-1].url.rsplit('/', 1)[-1]
        state = main.to_message(client.portal.call(main.runner.snapshot, sid))
        sockets[-1].send(json.dumps({**state, 'running': True}))
        expect(page.get_by_role('button', name='Thêm file và công cụ', exact=True)).to_be_disabled()
        hover_remove(page, 'discard-creative.txt').click()
        expect(page.get_by_role('link', name='discard-creative.txt')).to_have_count(0)
        sockets[-1].send(json.dumps(state))
        page.reload()
        expect(page.get_by_role('button', name='Thêm file và công cụ', exact=True)).to_be_enabled()
        expect(page.get_by_role('link', name='discard-creative.txt')).to_have_count(0)
        choose_from_menu(page, 'Thêm ảnh hoặc logo', {'name':'demo-logo.svg','mimeType':'image/svg+xml','buffer':SVG}, '.svg')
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
        role = page.get_by_role('combobox', name='Vai trò của demo-logo.svg')
        expect(role).to_have_css('padding-left', '12px')
        expect(role).to_have_css('padding-right', '40px')
        wrapper = role.locator('..').bounding_box()
        arrow = role.locator('..').locator('[data-slot=native-select-icon]').bounding_box()
        assert wrapper and arrow
        assert abs(wrapper['x'] + wrapper['width'] - arrow['x'] - arrow['width'] - 12) < 1
        role.select_option('image')
        expect(role).to_have_value('image')
        page.reload()
        role = page.get_by_role('combobox', name='Vai trò của demo-logo.svg')
        expect(role).to_have_value('image')
        role.select_option('logo')
        expect(role).to_have_value('logo')
        page.mouse.move(0, 0)
        remove_logo = page.get_by_role('button', name='Xóa file demo-logo.svg', exact=True)
        expect(remove_logo).to_have_css('opacity', '0')
        # Keyboard users reveal the same control without needing a mouse.
        remove_logo.focus()
        expect(remove_logo).to_have_css('opacity', '1')
        page.get_by_role('button', name='Thêm file và công cụ', exact=True).focus()
        expect(remove_logo).to_have_css('opacity', '0')
        page.get_by_role('img', name='Xem trước demo-logo.svg').hover()
        expect(remove_logo).to_have_css('opacity', '1')
        hover_remove(page, 'demo-logo.svg')
        page.screenshot(path=str(tmp_path / 'attachment-hover.png'))
        page.get_by_role('button', name='Thêm file và công cụ', exact=True).click()
        screenshot_composer_menu(page, tmp_path / 'composer-menu-creative.png')
        page.keyboard.press('Escape')
        page.get_by_role('radio', name='Clone · từ trang có sẵn').click()
        check_attachment_menu(page)
        page.get_by_role('button', name='Thêm file và công cụ', exact=True).click()
        screenshot_composer_menu(page, tmp_path / 'composer-menu-clone.png')
        page.keyboard.press('Escape')
        choose_from_menu(page, 'Thêm video', {'name':'discard-video.mp4','mimeType':'video/mp4','buffer':MP4}, '.mp4')
        hover_remove(page, 'discard-video.mp4').click()
        expect(page.get_by_role('link', name='discard-video.mp4')).to_have_count(0)
        page.get_by_role('button', name='Chuyển trang của chính bạn sang Next.js?').click()
        owned = page.get_by_role('checkbox', name='Đây là trang web của tôi', exact=False)
        owned.check()
        expect(owned).to_be_checked()
        owned.uncheck()
        expect(owned).not_to_be_checked()
        page.locator('input[type=file]:enabled').first.set_input_files({'name':'discard-clone.txt','mimeType':'text/plain','buffer':b'Delete the Clone draft.'})
        hover_remove(page, 'discard-clone.txt').click()
        expect(page.get_by_role('link', name='discard-clone.txt')).to_have_count(0)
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
        # Saved-file deletion also works after the session has been closed, in both modes.
        state = main.to_message(client.portal.call(main.runner.snapshot, sid))
        state['state'].update(mode='clone' if failure == 'partial-upload' else 'creative', step='B12', handover_closed=True)
        state.update(question=None, finished=True, running=False)
        sockets[-1].send(json.dumps(state))
        close_progress = page.get_by_role('button', name='Đóng tiến trình', exact=True)
        if close_progress.is_visible():
            close_progress.click()
        fault['delete'] = True
        hover_remove(page, 'demo-logo.svg').click()
        expect(page.get_by_role('alert').filter(has_text='Không kết nối được để xóa file')).to_be_visible()
        expect(page.get_by_role('link', name='demo-logo.svg')).to_be_visible()
        assert len(repo.list(sid)) == 2 and len(repo.blobs) == 2
        fault['delete'] = False
        for name in ['demo-logo.svg', 'demo-brief.txt']:
            hover_remove(page, name).click()
            expect(page.get_by_role('link', name=name)).to_have_count(0)
        assert not repo.list(sid) and not repo.blobs
        page.reload()
        expect(page.get_by_role('button', name='Thêm file và công cụ', exact=True)).to_be_enabled()
        expect(page.get_by_role('list', name='Các file đã đính kèm')).to_have_count(0)
        assert not list(tmp_path.rglob('attachments.json')) and not list(tmp_path.rglob('uploads'))
        assert not errors
        # Migrated approval tabs retain keyboard navigation and their associated panels.
        state = main.to_message(client.portal.call(main.runner.snapshot, sid))
        state['state'].update(step='B7', mode='creative', handover_closed=False,
                              design_md='Design fixture', product_md='Product fixture', plan_md='Plan fixture')
        state.update(running=False, finished=False, question={
            'step':'B7', 'kind':'approval', 'key':'approval', 'text':'Duyệt kế hoạch mẫu',
            'options':[], 'recommended':None, 'allow_free_text':False, 'note':None})
        sockets[-1].send(json.dumps(state))
        expect(page.get_by_role('tab', name='DESIGN.md')).to_be_visible()
        page.get_by_role('tab', name='DESIGN.md').focus()
        page.keyboard.press('ArrowRight')
        expect(page.get_by_role('tab', name='PRODUCT.md')).to_have_attribute('aria-selected', 'true')
        expect(page.get_by_role('tabpanel')).to_have_text('Product fixture')
        page.keyboard.press('End')
        expect(page.get_by_role('tab', name='PLAN.md')).to_have_attribute('aria-selected', 'true')
        expect(page.get_by_role('tabpanel')).to_have_text('Plan fixture')
        expect(page.get_by_role('button', name='Yêu cầu chỉnh sửa')).to_be_disabled()
        page.get_by_role('textbox', name='Muốn đổi gì?', exact=False).fill('Đổi khoảng cách')
        expect(page.get_by_role('button', name='Yêu cầu chỉnh sửa')).to_be_enabled()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        state['state'].update(step='B9', sections_planned=['hero', 'footer'], sections_checked=['hero'])
        state.update(running=True, question=None, notice='Đang kiểm tra các section')
        sockets[-1].send(json.dumps(state))
        expect(page.get_by_role('progressbar', name='Tiến độ kiểm tra các section')).to_have_attribute('aria-valuenow', '50')
        assert not errors
        touch = browser.new_context(viewport={'width':375, 'height':900}, has_touch=True, is_mobile=True)
        touch.route('http://localhost:8100/**', http)
        touch.route_web_socket('ws://localhost:8100/ws/session/**', websocket)
        phone = touch.new_page()
        phone.goto('http://localhost:3000/')
        expect(phone.get_by_role('button', name='Thêm file và công cụ', exact=True)).to_be_enabled()
        choose_from_menu(phone, 'Thêm tài liệu', {'name':'touch-draft.txt','mimeType':'text/plain','buffer':b'Touch deletion fixture.'}, '.txt')
        touch_remove = phone.get_by_role('button', name='Xóa file touch-draft.txt', exact=True)
        expect(touch_remove).to_have_css('opacity', '1')
        touch_remove.tap()
        expect(phone.get_by_role('link', name='touch-draft.txt')).to_have_count(0)
        phone.get_by_role('button', name='Thêm file và công cụ', exact=True).tap()
        box = phone.get_by_role('menu', name='Thêm file và công cụ').bounding_box()
        assert box and box['x'] >= 0 and box['x'] + box['width'] <= 375
        screenshot_composer_menu(phone, tmp_path / 'composer-menu-mobile.png')
        browser.close()
