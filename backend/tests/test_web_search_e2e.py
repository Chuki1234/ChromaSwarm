"""Real Studio + Chromium: the composer's “+” menu web search mode, with a fake search (no paid model).

Run Studio on :3000, then CHROMASWARM_E2E=1 pytest tests/test_web_search_e2e.py.
"""
import json
import os
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from chromaswarm import main
from chromaswarm.agents.web_search import WebAnswer, sources_from
from chromaswarm.state_machine.graph import Deps, PipelineRunner

pytestmark = pytest.mark.skipif(os.environ.get('CHROMASWARM_E2E') != '1', reason='real Studio/Chromium; CHROMASWARM_E2E=1')
CORS = {'Access-Control-Allow-Origin': '*'}


class FakeSearch:
    def __init__(self):
        self.asked = []

    def answer(self, message, context):
        self.asked.append((message, context))
        return WebAnswer(reply='Năm nay landing page chuộng chữ lớn, nhiều khoảng trắng và một nút chính rõ ràng.',
                         sources=sources_from([
                             {'type': 'url_citation', 'url_citation': {'url': 'https://example.com/xu-huong', 'title': 'Xu hướng 2026'}},
                             {'type': 'url_citation', 'url_citation': {'url': 'https://design.example.org/landing', 'title': 'Landing'}}]))


def bridge(context, client):
    """Studio's HTTP + WebSocket calls go to the in-process app (memory attachment store)."""
    def http(route):
        req = route.request
        path = urlsplit(req.url).path
        if req.method == 'OPTIONS':
            route.fulfill(status=204, headers={**CORS, 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'})
        elif path == '/clone/sessions':
            route.fulfill(json={'enabled': False, 'sessions': []}, headers=CORS)
        elif not path.startswith('/sessions/'):
            route.fulfill(json={}, headers=CORS)
        else:
            r = client.request(req.method, req.url.replace('http://localhost:8100', ''), content=req.post_data_buffer,
                               headers={'Content-Type': req.headers.get('content-type', 'application/json')})
            route.fulfill(status=r.status_code, body=r.content, headers={**dict(r.headers), **CORS})

    def websocket(ws):
        sid = ws.url.rsplit('/', 1)[-1]
        ws.send(json.dumps(main.to_message(client.portal.call(main.runner.start, sid))))

        def received(raw):
            message = json.loads(raw)

            class Sink:
                def __init__(self): self.messages = []
                async def send_json(self, m): self.messages.append(m)

            sink = Sink()
            main.CLIENTS[sid].add(sink)
            try:
                if message.get('type') == 'submission':
                    client.portal.call(main.deliver_submission, sid, sink, message['id'])
            finally:
                main.CLIENTS[sid].discard(sink)
            for m in sink.messages:
                ws.send(json.dumps(m))
        ws.on_message(received)

    context.route('http://localhost:8100/**', http)
    context.route_web_socket('ws://localhost:8100/ws/session/**', websocket)


def test_web_search_mode_from_the_plus_menu(tmp_path, monkeypatch):
    search = FakeSearch()
    monkeypatch.setattr(main, 'WORKSPACES', tmp_path)
    monkeypatch.setattr(main, 'runner', PipelineRunner(Deps(artifacts_root=tmp_path)))
    monkeypatch.setattr(main, 'web_search', search)
    with TestClient(main.app) as client, sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={'width': 1440, 'height': 1000}, color_scheme='dark')
        bridge(context, client)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto('http://localhost:3000/')
        plus = page.get_by_role('button', name='Thêm file và công cụ', exact=True)
        expect(plus).to_be_enabled()
        field = page.get_by_role('textbox', name='Nhắn cho Chroma')
        # A dark operating system must not grey out the light Studio's fields (shadcn `dark:` classes).
        assert field.evaluate('e => getComputedStyle(e).backgroundColor') == 'rgba(0, 0, 0, 0)'

        # One row like the user's reference (“+”, field, send); a second line opens it into two, emptying closes it.
        form = page.locator('form[data-swarm-section="chat-bar"]:visible')
        assert form.bounding_box()['height'] <= 64
        field.fill('Landing page bán nến thơm handmade, phong cách sang trọng, nền kem, màu xanh rêu. ' * 3)
        expect(form).to_have_attribute('data-expanded', 'true')
        assert field.bounding_box()['y'] + field.bounding_box()['height'] <= plus.bounding_box()['y'] + 1
        field.fill('')
        expect(form).not_to_have_attribute('data-expanded', 'true')
        assert form.bounding_box()['height'] <= 64
        field.type('Dòng một')
        field.press('Shift+Enter')
        expect(form).to_have_attribute('data-expanded', 'true')
        field.fill('')
        page.set_viewport_size({'width': 375, 'height': 900})
        assert form.bounding_box()['height'] <= 64
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.set_viewport_size({'width': 1440, 'height': 1000})

        # Clone talks through its link form: its menu has files only.
        page.get_by_role('radio', name='Clone · từ trang có sẵn').click()
        page.get_by_role('button', name='Thêm file và công cụ', exact=True).click()
        menu = page.get_by_role('menu', name='Thêm file và công cụ')
        expect(menu.get_by_role('menuitem')).to_have_count(3)
        expect(menu.get_by_role('menuitemcheckbox')).to_have_count(0)
        page.keyboard.press('Escape')
        page.get_by_role('radio', name='Creative · từ ý tưởng').click()

        # Keyboard: open, walk to the toggle, switch it on; focus returns to “+”.
        plus.focus()
        plus.press('Enter')
        toggle = menu.get_by_role('menuitemcheckbox', name='Tìm kiếm trên mạng')
        expect(toggle).to_have_attribute('aria-checked', 'false')
        page.keyboard.press('End')
        expect(toggle).to_be_focused()
        page.keyboard.press('Enter')
        expect(menu).to_have_count(0)
        expect(plus).to_be_focused()
        pill = page.get_by_role('button', name='Tắt tìm kiếm trên mạng')
        expect(pill).to_be_visible()
        expect(field).to_have_attribute('placeholder', 'Tìm kiếm trên mạng…')
        plus.click()
        expect(toggle).to_have_attribute('aria-checked', 'true')
        expect(menu).to_have_css('opacity', '1')
        page.screenshot(path=str(tmp_path / 'web-search-menu.png'))
        page.keyboard.press('Escape')
        expect(menu).to_have_count(0)
        form.screenshot(path=str(tmp_path / 'web-search-pill.png'), animations='disabled')

        # The first message, with search on, is a web question: B1's question stays pending.
        field.fill('Xu hướng landing page năm nay là gì?')
        field.press('Enter')
        bubble = page.get_by_role('list', name='Hội thoại với Chroma').get_by_role('listitem').filter(has_text='Xu hướng landing page')
        expect(bubble).to_contain_text('Tìm kiếm trên mạng')
        expect(page.get_by_text('chuộng chữ lớn', exact=False)).to_be_visible()
        sources = page.get_by_role('list', name='Nguồn')
        expect(sources.get_by_role('link')).to_have_count(2)
        expect(sources.get_by_role('link').first).to_have_attribute('href', 'https://example.com/xu-huong')
        expect(sources.get_by_role('link').first).to_contain_text('example.com')
        assert len(search.asked) == 1 and search.asked[0][1]['buoc'] == 'B1'
        page.locator('[data-swarm-section="conversation"]').screenshot(path=str(tmp_path / 'web-search-answer.png'))

        # The mode stays on until turned off; then a plain message answers the pending question.
        expect(pill).to_be_visible()
        pill.click()
        expect(pill).to_have_count(0)
        field = page.get_by_role('textbox', name='Nhắn cho Chroma')
        expect(field).to_be_enabled()
        field.fill('Mình muốn làm web bán giày thể thao')
        field.press('Enter')
        expect(page.get_by_text('Landing Page', exact=False).first).to_be_visible()
        assert len(search.asked) == 1

        for width in [320, 375, 768]:
            page.set_viewport_size({'width': width, 'height': 900})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            # The header's progress button shortens its label instead of running off the screen.
            right = page.locator('[data-swarm-id="toggle-progress"]').evaluate('e => e.getBoundingClientRect().right')
            assert right <= width, (width, right)
        close_progress = page.get_by_role('button', name='Đóng tiến trình', exact=True)
        if close_progress.is_visible():  # below 1024px the progress panel is a drawer over the thread
            close_progress.click()
        page.get_by_role('button', name='Thêm file và công cụ', exact=True).click()
        phone_menu = page.get_by_role('menu', name='Thêm file và công cụ')
        expect(phone_menu).to_have_css('opacity', '1')
        box = phone_menu.bounding_box()
        assert box and box['x'] >= 0 and box['x'] + box['width'] <= 768
        page.screenshot(path=str(tmp_path / 'web-search-menu-phone.png'))
        assert not errors
        browser.close()
