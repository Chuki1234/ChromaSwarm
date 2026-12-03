"""Real Studio + Chromium, isolated transport: section picker, separate assets, reload and responsive layout.

Run with Studio on :3000 and CHROMASWARM_E2E=1. No model or cloud database calls.
"""
import json
import os
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

from chromaswarm.state_machine.pipeline_state import PipelineState

pytestmark = pytest.mark.skipif(os.environ.get('CHROMASWARM_E2E') != '1', reason='real Studio; CHROMASWARM_E2E=1')


@pytest.mark.parametrize('legacy', [False, True])
def test_section_sketch_picker_reload_and_responsive_layout(tmp_path, legacy):
    previews = [{'id': sid, 'name': label, 'top': top, 'width': 1440, 'height': height,
                 'source': f'source-{i:02}.jpg', 'sketch': f'outline-{i:02}.jpg'}
                for i, (sid, label, top, height) in enumerate([
                    ('reviews', 'Lời khách hàng', 0, 1100), ('faq', 'Hỏi đáp', 1100, 400)], 1)]
    manifest = {'coverage': 97.2, 'section_previews': previews}
    state = PipelineState(session_id='s-sketch-ui', raw_prompt='fixture').model_dump(mode='json')
    state.update(step='B7', mode='clone', clone={'url': 'https://example.com', 'owned': False, 'title': 'Fixture', 'notes': [],
                 'sketch': {'coverage': 81, 'pairs': ['ref-01.jpg']} if legacy else manifest})
    snapshot = {'type': 'state', 'state': state, 'question': None, 'notice': None, 'running': False,
                'finished': False, 'missing': [], 'tools': [], 'clarity_score': 100}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 1100})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.add_init_script("localStorage.setItem('chromaswarm-session','s-sketch-ui'); localStorage.setItem('chromaswarm-progress','closed');")

        def route_http(route):
            path = urlsplit(route.request.url).path
            headers = {'Access-Control-Allow-Origin': '*'}
            if path.endswith('/manifest.json'):
                route.fulfill(json=manifest, headers=headers)
            elif '/sketch/' in path:
                route.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="1100"><rect x="144" y="200" width="500" height="400" fill="#ddd"/><rect x="732" y="200" width="500" height="400" fill="#aaa"/></svg>', headers=headers)
            elif path == '/clone/sessions':
                route.fulfill(json={'enabled': False, 'sessions': []}, headers=headers)
            elif path.endswith('/messages'):
                route.fulfill(json={'messages': []}, headers=headers)
            else:
                route.fulfill(json={'attachments': []}, headers=headers)

        page.route('http://localhost:8100/**', route_http)
        page.route_web_socket('**/ws/session/**', lambda ws: ws.send(json.dumps(snapshot)))
        page.goto('http://localhost:3000/')
        card = page.locator('[data-swarm-section="sketch-read"]')
        picker = card.get_by_label('Chọn section', exact=False)
        expect(picker).to_have_value('0')
        expect(card.get_by_role('img')).to_have_count(2)
        expect(card.get_by_role('img', name='Ảnh trang gốc — Lời khách hàng')).to_have_attribute('src', 'http://localhost:8100/sessions/s-sketch-ui/sketch/source-01.jpg')
        expect(card.get_by_role('img', name='Sketch — Lời khách hàng')).to_have_attribute('src', 'http://localhost:8100/sessions/s-sketch-ui/sketch/outline-01.jpg')
        # Native selection updates the figures; explicit navigation controls work with the keyboard.
        picker.focus()
        expect(picker).to_be_focused()
        picker.select_option('1')
        expect(picker).to_have_value('1')
        expect(card.get_by_role('button', name='Section sau')).to_be_disabled()
        card.get_by_role('button', name='Section trước').focus()
        page.keyboard.press('Enter')
        expect(picker).to_have_value('0')
        for width in [320, 768, 1024, 1440]:
            page.set_viewport_size({'width': width, 'height': 1100})
            card.scroll_into_view_if_needed()
            expect(card).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            boxes = [img.bounding_box() for img in card.get_by_role('img').all()]
            assert all(b and b['width'] > 0 for b in boxes)
            if width < 768:
                assert boxes[1]['y'] > boxes[0]['y'] + boxes[0]['height']
            else:
                assert abs(boxes[0]['y'] - boxes[1]['y']) <= 2
            if width in [320, 1440]:
                card.screenshot(path=str(tmp_path / f'sketch-{width}.png'), animations='disabled')
        page.reload()
        expect(picker).to_have_value('0')
        expect(card.get_by_role('img')).to_have_count(2)
        assert not errors
        browser.close()
