"""Real navigation/streamed-document and public experience selector regressions."""
import asyncio
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import pytest
from playwright.async_api import async_playwright

from chromaswarm.clone.reader import READER_JS, analyse
from chromaswarm.clone.reference_page import ReferencePage, ReferenceReadError, ExperienceMismatch, open_reference


@pytest.fixture
def site():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            if path.startswith('/budget-'):
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length', '40')
                self.end_headers()
                self.wfile.write(b'x'*40)
                return
            if path == '/choose':
                self.send_response(303)
                self.send_header('Set-Cookie', 'fixture-experience=full; Path=/; SameSite=Lax')
                self.send_header('Location', '/modes')
                self.end_headers()
                return
            full = 'fixture-experience=full' in self.headers.get('Cookie', '')
            if path == '/budget':
                html = ''.join(f'<link rel="preload" as="fetch" href="/budget-{i}.bin" crossorigin>' for i in range(3))
            elif path == '/canvas-detach':
                html = '''<canvas id="first" width="16" height="16"></canvas>
                  <canvas id="removed" width="16" height="16"></canvas><canvas id="last" width="16" height="16"></canvas>
                  <script>for(let [id,color]of[['first','red'],['last','blue']]){let c=document.getElementById(id).getContext('2d');c.fillStyle=color;c.fillRect(0,0,16,16)}
                  let first=document.getElementById('first'),original=first.toDataURL.bind(first);
                  first.toDataURL=(...a)=>{document.getElementById('removed')?.remove();return original(...a)};</script>'''
            elif path == '/canvases':
                html = '''<canvas style="display:none"></canvas>
                  <canvas id="moving" width="32" height="32" style="animation:move .2s infinite alternate"></canvas>
                  <style>@keyframes move{to{transform:translateX(100px)}}</style>
                  <script>let c=document.querySelector('#moving').getContext('2d');c.fillStyle='red';c.fillRect(0,0,32,32)</script>'''
            elif path in ('/modes', '/lite', '/blocked'):
                lite = path in ('/lite', '/blocked')
                modes = '''<form id="experience" action="/choose">
                  <button type="button" name="mode" value="full" aria-label="Full experience" %s %s>Full</button>
                  <button type="button" name="mode" value="lite" aria-label="Quick mode" %s>Quick</button>
                  </form>''' % ('aria-current="true"' if not lite else '',
                                ('disabled' if path=='/blocked' else 'popovertarget="experience-confirm"') if lite else '',
                                'aria-current="true"' if lite else '')
                confirm = '''<div id="experience-confirm" popover role="dialog" aria-labelledby="confirm-title">
                  <h2 id="confirm-title">Go full experience?</h2>
                  <button type="submit" form="experience" name="mode" value="full">Continue</button></div>'''
                boot = not full and not lite
                html = f'''{modes}{confirm}<button aria-label="Open menu" {'disabled' if boot else ''}>Menu</button>
                  <main><section style="min-height:500px"><h1>{'Quick page' if lite else 'Full page'}</h1><p>Real page content</p></section></main>'''
                if boot:
                    html += "<script>setTimeout(()=>location.replace('/lite'),700)</script>"
            else:
                html = '<header>Fixture navigation</header><main style="height:1800px"><section style="min-height:500px"><h1>Final page</h1><p>Complete new document</p></section></main>'
                if path == '/replace':
                    html = '<h1>Old page</h1><div style="height:2000px"></div><script>setTimeout(()=>location.replace("/stream"),700)</script>'
                if path == '/loop':
                    html += '<script>setTimeout(()=>location.replace("/loop"),700)</script>'
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            try:
                self.wfile.write(b'<!doctype html><html><head><title>Fixture</title></head>')
                self.wfile.flush()
                if path == '/stream':
                    time.sleep(.3)  # replacement document genuinely exists before its body arrives
                self.wfile.write(('<body>'+html+'</body></html>').encode())
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()


def test_reader_restarts_all_measurements_after_streamed_document_replacement(site, tmp_path):
    a = asyncio.run(analyse(site+'/replace', snapshot_dir=tmp_path))
    assert 'Final page' in str(a.content) and 'Old page' not in str(a.content)
    assert a.experience['url']==site+'/stream'
    assert a.experience['status']=='verified'
    assert 'Final page' in (tmp_path/'index.html').read_text()
    assert (tmp_path/'REFERENCE_READ.json').exists()


def test_style_dna_scrape_also_recovers_document_replacement(site):
    from chromaswarm.playwright_engine.style_dna_scraper import scrape_url
    result = asyncio.run(scrape_url(site+'/replace'))
    assert result is not None


def test_navigation_in_the_middle_of_extraction_discards_the_old_result(site):
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                ref = await open_reference(page, site+'/', timeout=8)
                calls = []
                async def extract():
                    title = await page.locator('h1').inner_text()
                    calls.append(title)
                    if len(calls)==1:
                        await page.goto(site+'/stream')
                        return 'discard me'
                    return title
                value = await ref.read(extract, settle=False)
                return value, calls
            finally:
                await b.close()
    value, calls = asyncio.run(run())
    assert value=='Final page' and len(calls)==2


def test_inspector_verification_outlives_preparation_budget_but_still_detects_navigation(site):
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                ref = await open_reference(page, site+'/', timeout=8)
                initial = dict(ref.state)
                ref.deadline = time.monotonic()-1  # a long Master pass consumed preparation time
                await ref.assert_same(initial)
                with pytest.raises(ReferenceReadError, match='Hết thời gian'):
                    await ref.assert_same(initial, within_deadline=True)
                await page.goto(site+'/stream')
                with pytest.raises(ReferenceReadError, match='Document thay đổi'):
                    await ref.assert_same(initial)
            finally:
                await b.close()
    asyncio.run(run())


def test_infinite_navigation_fails_with_a_bounded_explicit_error(site):
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                await page.goto(site+'/loop')
                ref = ReferencePage(page, timeout=8, attempts=2)
                await ref.read(lambda: page.evaluate(READER_JS, True))
            finally:
                await b.close()
    with pytest.raises(ReferenceReadError, match='liên tục tải lại'):
        asyncio.run(run())


def test_downgrade_selects_full_via_source_form_and_confirmation_without_cookie_injection(site):
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                ref = await open_reference(page, site+'/modes', timeout=10)
                raw = await ref.read(lambda:page.evaluate(READER_JS, True))
                return ref.report(), raw, await page.context.cookies()
            finally:
                await b.close()
    report, raw, cookies = asyncio.run(run())
    assert report['selected']=='Full experience'
    assert any(e['kind']=='select_experience' for e in report['events'])
    assert 'Full page' in str(raw) and 'Quick page' not in str(raw)
    assert any(c['name']=='fixture-experience' and c['value']=='full' for c in cookies)


def test_unselectable_full_is_a_failure_instead_of_a_successful_quick_read(site):
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                await open_reference(page, site+'/blocked', timeout=3)
            finally:
                await b.close()
    with pytest.raises(ExperienceMismatch):
        asyncio.run(run())


def test_site_without_experience_selector_keeps_normal_content(site):
    a = asyncio.run(analyse(site+'/'))
    assert a.experience['selected'] is None and a.experience['status']=='verified'
    assert 'Final page' in str(a.content)


def test_document_open_with_same_time_origin_also_discards_old_measurements(site):
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                ref = await open_reference(page, site+'/', timeout=8)
                calls = []
                async def extract():
                    heading = await page.locator('h1').inner_text()
                    calls.append(heading)
                    if len(calls)==1:
                        await page.evaluate('document.open();document.write("<h1>Replacement</h1>");document.close()')
                    return heading
                return await ref.read(extract, settle=False), calls
            finally:
                await b.close()
    value, calls = asyncio.run(run())
    assert value=='Replacement' and calls==['Final page','Replacement']


def test_graph_read_consistency_error_keeps_url_and_does_not_blame_the_link(tmp_path):
    from chromaswarm.state_machine.graph import Deps, PipelineRunner
    from tests.test_clone import drive
    async def fail(url, owned):
        raise ReferenceReadError('Trang liên tục tải lại khi đọc')
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fail))
    snap = asyncio.run(drive(runner, 'read-error', ['clone', {'url':'https://example.com/'}]))
    assert 'https://example.com/' in snap['notice'] and 'nhất quán' in snap['notice']
    assert 'kiểm tra link' not in snap['notice']


def test_experience_error_in_motion_prevents_a_success_verdict(tmp_path):
    from chromaswarm.state_machine.graph import Deps, PipelineRunner
    from tests.test_clone import drive, fake_reader
    from tests.test_clone_verdict import _clone
    from chromaswarm.clone.verdict import judge
    from chromaswarm.state_machine.pipeline_state import PipelineState
    async def fail(url, boxes):
        raise ExperienceMismatch('Không giữ được Full experience')
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader(), motion_check=fail))
    snap = asyncio.run(drive(runner, 'motion-error', ['clone', {'url':'https://example.com/'}]))
    evidence = snap['pipeline'].clone.experience
    assert evidence['status']=='unverified' and evidence['failed_stage']=='motion'
    clone = _clone()
    clone.experience = evidence
    verdict = judge(PipelineState(session_id='s', clone=clone, qa_passed=True),
                    {'total':1,'passed':1,'pct':100,'sections':[]})
    assert verdict.status=='failed' and 'trải nghiệm' in verdict.title


def test_optional_canvas_stills_do_not_wait_for_hidden_or_moving_elements(site, tmp_path):
    from chromaswarm.clone.source import capture_source
    import cv2
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                await page.goto(site+'/canvases')
                return await asyncio.wait_for(capture_source(page, tmp_path, {}), 8)
            finally:
                await b.close()
    snapshot = asyncio.run(run())
    assert any(f['url']=='canvas:0' and 'hidden' in f['reason'] for f in snapshot['failures'])
    pixels = cv2.imread(str(tmp_path/'canvas-1.png'))
    assert pixels.shape[:2]==(32,32) and list(pixels[0,0])==[0,0,255]
    assert (tmp_path/'SOURCE_MANIFEST.json').is_file()


def test_parallel_asset_downloads_still_obey_total_byte_budget(site, tmp_path, monkeypatch):
    from chromaswarm.clone import source
    monkeypatch.setattr(source, 'MAX_TOTAL', 70)
    monkeypatch.setattr(source, 'MAX_FILE', 50)
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                await page.goto(site+'/budget')
                return await source.capture_source(page, tmp_path, {})
            finally:
                await b.close()
    snapshot = asyncio.run(run())
    assert snapshot['bytes']==40 and snapshot['assets']==1
    assert sum('byte budget exceeded' in f['reason'] for f in snapshot['failures'])>=2


def test_canvas_removed_mid_capture_cannot_shift_another_canvas_into_its_slot(site, tmp_path):
    from chromaswarm.clone.source import capture_source
    import cv2
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            try:
                page = await b.new_page()
                await page.goto(site+'/canvas-detach')
                return await asyncio.wait_for(capture_source(page, tmp_path, {}), 8)
            finally:
                await b.close()
    snapshot = asyncio.run(run())
    assert any(f['url']=='canvas:1' and 'detached' in f['reason'] for f in snapshot['failures'])
    assert list(cv2.imread(str(tmp_path/'canvas-0.png'))[0,0])==[0,0,255]
    assert list(cv2.imread(str(tmp_path/'canvas-2.png'))[0,0])==[255,0,0]
    html = (tmp_path/'index.html').read_text()
    assert 'canvas-2.png' in html and 'data-cs-fallback=' not in html


def test_a_transient_busy_browser_does_not_fail_the_first_readiness_probe():
    class BusyPage:
        calls = 0
        async def evaluate(self, script):
            self.calls += 1
            if self.calls==1:
                await asyncio.sleep(.1)
            return {'document':'stable','url':'https://example.com/','ready':'complete','body':True,
                    'busy':False,'fonts':'loaded','modes':[]}
    async def run():
        ref = ReferencePage(BusyPage(), timeout=3, probe_timeout=.02)
        state = await ref.ready()
        return state, ref.events
    state, events = asyncio.run(run())
    assert state['document']=='stable' and any(e['kind']=='browser_busy' for e in events)
