"""Clone: the saved original page (clone/source.py) runs again inside the rebuilt app.

A small single-page app: its script draws the page into #root, imports a chunk next to it and a second one
by a path it puts together at run time (as Vite's preload helper does), all under the site's own /assets/.
"""

from __future__ import annotations

import asyncio
import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote
import hashlib
import json
import subprocess

from playwright.async_api import async_playwright

from chromaswarm.build import runtime as runtime_module
from chromaswarm.build.runtime import LocalBuildRuntime
from chromaswarm.clone import components as cmp
from chromaswarm.qa.master import QaFailure, QaReport, QaTest
from chromaswarm.clone.source import asset_name, capture_linked, capture_source, linked_targets, local_url, root_path, script_prefixes, record_source_responses, rewrite_scene_asset, rewrite_next_flight
from chromaswarm.developer.source_assets import ASSET_ROUTE

SITE = {
    "index.html": """<!doctype html><html><head><meta charset=utf-8><title>App</title>
<script type="module" crossorigin src="/assets/index.js"></script>
<link rel="manifest" href="/manifest.json"><link rel="preload" as="image" href="/assets/icon.svg?v=2">
<link rel="preload" as="image" imagesrcset="/assets/shot.svg?v=1 1x, /assets/shot.svg?v=2 2x">
<link rel="icon" href="/assets/gone.png"></head><body style="margin:0"><div id="root"></div></body></html>""",
    "assets/index.js": """import { section } from "./chunk.js";
const root = document.getElementById("root");
const names = ["Đầu trang", "Giữa trang", "Cuối trang"];
const draw = () => root.replaceChildren(...names.map((n, i) => section(n, 300 + i * 100)));
draw();
fetch('/assets/model.splinecode');
const base = "/";
import(base + "assets/words.js").then(w => { names[0] = w.title; setTimeout(draw, 300); });
""",
    "assets/chunk.js": """export function section(text, height) {
  const e = document.createElement("section"); e.style.height = height + "px"; e.textContent = text; return e; }""",
    "assets/words.js": 'export const title = "Tiêu đề từ tệp";',
    "manifest.json": '{"icons": [{"src": "/assets/icon.svg"}], "screenshots": [{"src": "assets/shot.svg"}]}',
    "assets/icon.svg": '<svg xmlns="http://www.w3.org/2000/svg"/>',
    "assets/shot.svg": '<svg xmlns="http://www.w3.org/2000/svg"/>',
    "assets/model.splinecode": 'binary-scene-fixture',
}
BOXES = {"hero": {"top": 0, "left": 0, "width": 1440, "height": 300},
         "features": {"top": 300, "left": 0, "width": 1440, "height": 400},
         "footer": {"top": 700, "left": 0, "width": 1440, "height": 500}}


def serve(folder):
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/"


def test_a_file_keeps_its_own_address_only_when_the_rebuilt_app_can_serve_it():
    page = "https://a.test/"
    assert root_path("https://a.test/assets/x-Ab1.js", page) == "assets/x-Ab1.js"
    assert root_path("https://a.test/static/logo.svg?dpl=release-1",page)=="static/logo.svg"
    assert root_path("https://a.test/static/logo.svg?dpl=release-1&w=200",page)is None
    for url in ("https://cdn.test/assets/x.js", "https://a.test/img?w=2", "https://a.test/_next/static/x.js",
                "https://a.test/api/data", "https://a.test/", "https://a.test/a/%2e%2e/x.js", "https://a.test/reference/x.js"):
        assert root_path(url, page) is None, url
    assert local_url("root/assets/x.js") == "/assets/x.js" and local_url("assets/ab/x.js") == "/reference/assets/ab/x.js"


def test_a_saved_name_reads_the_same_on_disk_and_in_the_pages_address():
    """The server decodes the address before it looks for the file, so a name with "%40" in it is never found."""
    urls = ("https://cdn.test/npm/bootstrap@5.2.3/dist/js/bootstrap.bundle.min.js",
            "https://cdn.test/f/My%20Font.woff2", "https://cdn.test/f/My_Font.woff2", "https://cdn.test/f/ảnh nền.png",
            "https://cdn.test/css2?family=Roboto+Slab:wght@400")
    names = [asset_name(u) for u in urls]
    assert names[0].endswith("/npm/bootstrap@5.2.3/dist/js/bootstrap.bundle.min.js")
    assert len(set(names)) == len(names)
    for url, name in zip(urls, names):
        assert "%" not in name and unquote(local_url(name)) == local_url(name), url
        assert name.endswith(Path(url.split("?")[0]).suffix), url


def test_flight_relocation_preserves_text_byte_framing_across_script_chunks():
    import re
    text = "const p='/_next/chunk.js';const template=`/_next/image?url=${name}`;\nconst label='Tiếng Việt </script>';"
    stream = ':HL["/_next/style.css","style"]\n1:T'+format(len(text.encode()),'x')+','+text+'2:I[42,["/_next/entry.js"]]\n'
    def push(s):
        return '<script>self.__next_f.push('+json.dumps([1,s]).replace('<','\\u003c')+')</script>'
    html = push(stream[:22])+push(stream[22:])
    result = rewrite_next_flight(html, {'/_next/':'/reference/assets/host/_next/'})
    decoded = ''.join(json.loads(m[1])[1] for m in re.finditer(r'self\.__next_f\.push\((\[.*?\])\)</script>',result,re.S))
    assert decoded.startswith(':HL["/reference/assets/host/_next/style.css","style"]\n')
    data = decoded.encode();m = re.search(rb'1:T([0-9a-f]+),', data)
    end = m.end()+int(m[1],16)
    assert data[m.end():end].decode()==text.replace('/_next/','/reference/assets/host/_next/')
    assert data[end:].decode()=='2:I[42,["/reference/assets/host/_next/entry.js"]]\n'
    assert result.count('</script>') == 2 and '\\u003c/script>' in result


def test_flight_binary_chunks_remain_opaque_and_in_order_during_relocation():
    import base64,re
    binary=b'\x00\xff"/_next/opaque.bin"\n\x00'
    text="const u=`/_next/entry.js`; Tiếng Việt"
    pieces=[[1,'1:A'+format(len(binary),'x')+','],[3,base64.b64encode(binary).decode()],
            [1,'2:T'+format(len(text.encode()),'x')+','+text+'3:I[42,["/_next/chunk.js"]]\n']]
    original=''.join('<script>self.__next_f.push('+json.dumps(p)+')</script>'for p in pieces)
    saved=rewrite_next_flight(original,{'/_next/':'/reference/assets/host/_next/'})
    rows=[json.loads(m[1])for m in re.finditer(r'self\.__next_f\.push\((\[.*?\])\)</script>',saved,re.S)]
    data=b''.join(r[1].encode()if r[0]==1 else base64.b64decode(r[1])for r in rows)
    first=b'1:A'+format(len(binary),'x').encode()+b','+binary
    assert data.startswith(first)
    length=re.match(rb'2:T([0-9a-f]+),',data[len(first):]);start=len(first)+length.end()
    expected=text.replace('/_next/','/reference/assets/host/_next/').encode()
    assert data[start:start+int(length[1],16)]==expected
    assert data[start+len(expected):]==b'3:I[42,["/reference/assets/host/_next/chunk.js"]]\n'


def test_the_saved_app_runs_again_and_its_sections_stay_marked(tmp_path):
    for name, text in SITE.items():
        (tmp_path / "site" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "site" / name).write_text(text, encoding="utf-8")
    runtime = LocalBuildRuntime(tmp_path / "ws", headed=False)
    out = tmp_path / "ws" / "s1" / "artifacts" / "source"

    async def run():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            original, url = serve(tmp_path / "site")
            await page.goto(url, wait_until="networkidle")
            await page.wait_for_timeout(800)
            snapshot = await capture_source(page, out, BOXES)
            original.shutdown()  # the rebuilt page must not need the original any more

            runtime.use_source_snapshot("s1", snapshot, ["hero", "features", "footer"])
            public = runtime._s("s1").workspace.root / "public"
            # what only a visible browser asks for is saved too; a link the original cannot serve is dropped
            for name in ("manifest.json", "assets/icon.svg", "assets/shot.svg", "assets/model.splinecode"):
                assert (public / name).is_file(), name
            assert "gone.png" not in (public / "reference/index.html").read_text()
            assert "/assets/shot.svg?v=" not in (public / "reference/index.html").read_text()
            assert runtime._s("s1").source_missing <= {"/assets/gone.png", "/favicon.ico"}
            assert (public / "assets/index.js").read_text() == SITE["assets/index.js"]  # as written, where it was
            # what app/route.ts does: the saved document at "/", every other file from public/
            (public / "index.html").write_text((public / "reference/index.html").read_text(), encoding="utf-8")
            rebuilt, url = serve(public)
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            failed, errors = [], []
            page.on("response", lambda r: failed.append(r.url) if r.status >= 400 and not r.url.endswith("favicon.ico") else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            await page.goto(url, wait_until="networkidle")
            await page.wait_for_timeout(1500)  # the app has redrawn itself twice
            s = runtime._s("s1")
            s.page = page
            await runtime._sections_drawn(s)
            found = await page.evaluate(
                "() => [...document.querySelectorAll('[data-swarm-section]')].map(e => [e.dataset.swarmSection, e.textContent])")
            await page.set_viewport_size({"width": 375, "height": 800})
            kept = await page.locator("[data-swarm-section]").count()
            rebuilt.shutdown()
            await browser.close()
            return failed, errors, found, kept

    failed, errors, found, kept = asyncio.run(run())
    assert not failed and not errors, (failed, errors)
    assert found == [["hero", "Tiêu đề từ tệp"], ["features", "Giữa trang"], ["footer", "Cuối trang"]]
    assert kept == 3


def test_query_assets_do_not_relocate_the_whole_public_folder():
    mapping = {"https://a.test/static/cube.splinecode": "root/static/cube.splinecode",
               "https://a.test/static/picture.jpg?w=2": "assets/hash/static/picture-2.jpg",
               "https://a.test/_next/static/chunk.js": "assets/hash/_next/static/chunk.js"}
    assert script_prefixes(mapping) == {("https://a.test", "/_next/"): "/reference/assets/hash/_next/"}


def test_scene_texture_and_buffer_urls_are_rewritten_without_touching_other_json():
    base='https://source.test/models/a.gltf'
    mapping={'https://source.test/texture.png':'root/texture.png', 'https://cdn.test/a.bin':'assets/hash/a.bin'}
    doc={'asset':{'version':'2.0'},'images':[{'uri':'../texture.png'}],'buffers':[{'uri':'https://cdn.test/a.bin'}]}
    actual=json.loads(rewrite_scene_asset(json.dumps(doc).encode(),base,mapping))
    assert actual['images'][0]['uri']=='/texture.png' and actual['buffers'][0]['uri']=='/reference/assets/hash/a.bin'
    other=b'{"unrelated":"../texture.png"}'
    assert rewrite_scene_asset(other,base,mapping)==other


def test_runtime_asset_urls_resolve_only_to_captured_files(tmp_path):
    """Run the actual generated handler: hydration builds new optimized-image URLs, without a deployment ID.
    It must return the saved image, preserve MIME and binary scene bytes, and never proxy an unknown URL.
    """
    public = tmp_path / "public"
    (public / "reference").mkdir(parents=True)
    resources = []
    for url, data, mime in (
        ("https://source.test/_next/image?url=%2Fstatic%2Ffloor.jpg&w=1920&q=100&dpl=old", b"floor1920", "image/jpeg"),
        ("https://source.test/_next/image?url=%2Fstatic%2Ffloor.jpg&w=3840&q=100", b"floor3840", "image/jpeg"),
        ("https://source.test/static/cube.splinecode", b"\x00\xffscene", "application/octet-stream"),
    ):
        name = "root/static/cube.splinecode" if url.endswith("splinecode") else asset_name(url)
        file = public / (name[5:] if name.startswith("root/") else "reference/" + name)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        resources.append({"url": url, "file": name, "mime": mime})
    (public / "reference/SOURCE_MANIFEST.json").write_text(json.dumps({"resources": resources}))
    (tmp_path / "route.mjs").write_text(ASSET_ROUTE)
    host = hashlib.sha256(b"https://source.test").hexdigest()[:12]
    paths = [f"/reference/assets/{host}/_next/image?url=%2Fstatic%2Ffloor.jpg&w=1600&q=100",
             f"/reference/assets/{host}/_next/image?url=%2Freference%2Fassets%2F{host}%2Fstatic%2Ffloor.jpg&w=3840&q=100&dpl=new",
             f"/reference/assets/{host}/static/cube.splinecode",
             f"/reference/assets/{host}/_next/image?url=https%3A%2F%2Funread.test%2Fx.jpg&w=1920",
             f"/reference/assets/{host}/api/private"]
    (tmp_path / "test.mjs").write_text('''import {GET} from './route.mjs';
const out=[];
for(const path of ''' + json.dumps(paths) + ''') {
 const response=await GET(new Request('http://local.test'+path));
 out.push({status:response.status,mime:response.headers.get('content-type'),bytes:[...new Uint8Array(await response.arrayBuffer())]});
}
console.log(JSON.stringify(out));''')
    result = subprocess.run(["node", "test.mjs"], cwd=tmp_path, capture_output=True, text=True, check=True)
    actual = json.loads(result.stdout)
    assert [r["status"] for r in actual] == [200, 200, 200, 404, 404]
    assert bytes(actual[0]["bytes"]) == b"floor1920" and actual[0]["mime"] == "image/jpeg"
    assert bytes(actual[1]["bytes"]) == b"floor3840"
    assert bytes(actual[2]["bytes"]) == b"\x00\xffscene"


def test_browser_negotiated_image_bytes_are_kept_and_api_payloads_are_excluded(tmp_path):
    import cv2
    import numpy as np
    from http.server import BaseHTTPRequestHandler
    original = cv2.imencode('.png', np.full((16,16,3), (10,30,180), np.uint8))[1].tobytes()
    fallback = cv2.imencode('.png', np.full((16,16,3), (180,30,10), np.uint8))[1].tobytes()
    html = b'<img src="/negotiated"><script>fetch("/api/data");fetch("/decoder.js")</script>'
    class Site(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_GET(self):
            body, mime = (html,'text/html') if self.path=='/' else (b'{"private":"not-an-asset"}','application/json') if self.path=='/api/data' else (b'const decoder="public-worker-code"','text/javascript') if self.path=='/decoder.js' else (original if 'image/' in self.headers.get('Accept','') else fallback,'image/png')
            self.send_response(200);self.send_header('Content-Type',mime);self.end_headers();self.wfile.write(body)
    server=ThreadingHTTPServer(('127.0.0.1',0),Site)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    out=tmp_path/'saved'
    async def run():
        async with async_playwright() as pw:
            browser=await pw.chromium.launch();page=await browser.new_page()
            record_source_responses(page)
            await page.goto(f'http://127.0.0.1:{server.server_port}/',wait_until='networkidle')
            await capture_source(page,out,{})
            await browser.close()
    try: asyncio.run(run())
    finally: server.shutdown()
    manifest=json.loads((out/'SOURCE_MANIFEST.json').read_text())
    image=next(r for r in manifest['resources'] if r['url'].endswith('/negotiated'))
    assert (out/image['file']).read_bytes()==original
    assert not any('/api/data' in r['url'] for r in manifest['resources'])
    assert manifest['backend_reads'] == ['/api/data']  # metadata only; no private response data exported
    decoder=next(r for r in manifest['resources'] if r['url'].endswith('/decoder.js'))
    assert (out/decoder['file']).read_bytes()==b'const decoder="public-worker-code"'


def test_frontend_backend_and_prefetch_warnings_do_not_hide_broken_scene_or_runtime(tmp_path):
    site=tmp_path/'site';site.mkdir()
    (site/'index.html').write_text('''<h1>Frontend fixture</h1><script>
      fetch('/api/slots');fetch('/work?_rsc=public',{headers:{'Next-Router-Prefetch':'1'}});
      fetch('/draco/decoder.js');setTimeout(()=>{throw Error('scene failed to initialize')},100);
    </script>''')
    server,url=serve(site)
    async def run():
        async with async_playwright() as pw:
            b=await pw.chromium.launch();page=await b.new_page()
            runtime=LocalBuildRuntime(tmp_path/'workspace',headed=False);s=runtime._s('frontend')
            s.source_snapshot=True;s.source_backend_reads={'/api/slots'};s.source_url=url
            runtime._listen_errors(s,page,s.console_errors)
            await page.goto(url,wait_until='networkidle');await page.wait_for_timeout(200)
            result=list(s.console_errors),list(s.network_warnings)
            await b.close();return result
    try:errors,warnings=asyncio.run(run())
    finally:server.shutdown()
    assert {w['kind']for w in warnings} == {'source-backend-read','prefetch'}
    assert any('/draco/decoder.js'in e for e in errors)
    assert any('scene failed to initialize'in e for e in errors)
    assert not any('/api/slots'in e or '/work?'in e for e in errors)


def test_frontend_dependency_never_makes_a_write_request_nonblocking(tmp_path):
    site=tmp_path/'site';site.mkdir()
    (site/'index.html').write_text('''<script>fetch('/api/slots',{method:'POST'});</script>''')
    server,url=serve(site)
    async def run():
        async with async_playwright() as pw:
            b=await pw.chromium.launch();page=await b.new_page()
            runtime=LocalBuildRuntime(tmp_path/'workspace',headed=False);s=runtime._s('frontend')
            s.source_snapshot=True;s.source_backend_reads={'/api/slots'};s.source_url=url
            runtime._listen_errors(s,page,s.console_errors)
            await page.goto(url,wait_until='networkidle')
            result=list(s.console_errors),list(s.network_warnings)
            await b.close();return result
    try:errors,warnings=asyncio.run(run())
    finally:server.shutdown()
    assert not warnings and any('/api/slots'in e for e in errors)


def test_hydrated_scene_is_restarted_from_its_ssr_bootstrap_not_a_live_canvas(tmp_path):
    site=tmp_path/'site';site.mkdir()
    (site/'index.html').write_text('<h1>Scene</h1><script type="module" src="/scene.js"></script>')
    (site/'scene.js').write_text('const c=document.createElement("canvas");c.width=200;c.height=160;document.body.append(c);c.getContext("2d").fillRect(20,20,40,40)')
    server,url=serve(site);out=tmp_path/'saved'
    async def run():
        async with async_playwright() as pw:
            b=await pw.chromium.launch();page=await b.new_page();record_source_responses(page)
            await page.goto(url,wait_until='networkidle');await capture_source(page,out,{})
            await b.close()
    try:asyncio.run(run())
    finally:server.shutdown()
    assert json.loads((out/'SOURCE_MANIFEST.json').read_text())['entry_mode']=='ssr-bootstrap'
    assert '<canvas' not in (out/'index.html').read_text()


def test_ssr_placeholder_canvas_does_not_force_hydrated_scene_snapshot(tmp_path, monkeypatch):
    site=tmp_path/'site';site.mkdir()
    (site/'index.html').write_text('<h1>Scene</h1><canvas id="placeholder"></canvas><script src="/scene.js"></script><script data-cf-beacon>{}</script>')
    (site/'scene.js').write_text('const c=document.createElement("canvas");c.id="live-scene";document.body.append(c);document.querySelector("h1").style.transform="translateY(42px)"')
    server,url=serve(site);out=tmp_path/'saved'
    async def run():
        async with async_playwright() as pw:
            b=await pw.chromium.launch();page=await b.new_page();record_source_responses(page)
            await page.goto(url,wait_until='networkidle')
            get = page.context.request.get
            async def no_document_refetch(address, **kwargs):
                if address == url:
                    raise AssertionError('Use captured browser response; a refetch may be blocked or select another experience')
                return await get(address, **kwargs)
            monkeypatch.setattr(page.context.request, 'get', no_document_refetch)
            await capture_source(page,out,{})
            await b.close()
    try:asyncio.run(run())
    finally:server.shutdown()
    html=(out/'index.html').read_text()
    assert json.loads((out/'SOURCE_MANIFEST.json').read_text())['entry_mode']=='ssr-bootstrap'
    assert 'id="placeholder"' in html and 'id="live-scene"' not in html
    assert 'translateY(42px)' not in html
    assert 'data-cf-beacon' not in html


def test_framework_ssr_without_canvas_does_not_boot_from_already_mutated_dom(tmp_path):
    site=tmp_path/'site';site.mkdir()
    (site/'index.html').write_text('<h1>Motion page</h1><script id="__NEXT_DATA__" type="application/json">{}</script><script src="/hydrate.js"></script>')
    (site/'hydrate.js').write_text('const h=document.querySelector("h1");h.style.transform="translateX(40px)";h.dataset.hydrated="yes"')
    server,url=serve(site);out=tmp_path/'saved'
    async def run():
        async with async_playwright()as pw:
            b=await pw.chromium.launch();p=await b.new_page();record_source_responses(p)
            await p.goto(url,wait_until='networkidle');result=await capture_source(p,out,{})
            await b.close();return result
    try:result=asyncio.run(run())
    finally:server.shutdown()
    assert result['entry_mode']=='ssr-bootstrap'
    assert 'data-hydrated'not in (out/'index.html').read_text()


def test_interaction_asset_discovery_keeps_audio_and_never_patches_generated_app(tmp_path):
    site=tmp_path/'site';site.mkdir();(site/'index.html').write_text('<h1>Sound UI</h1><button id="play" onclick="fetch(\'/interaction.wav\');fetch(\'/private.json\')">Play</button>')
    (site/'interaction.wav').write_bytes(b'RIFF-public-frontend-audio')
    (site/'private.json').write_text('{"token":"never-export-this"}')
    server,url=serve(site);out=tmp_path/'source'
    from chromaswarm.clone.source import merge_runtime_assets
    async def run():
        async with async_playwright()as pw:
            b=await pw.chromium.launch();p=await b.new_page();record_source_responses(p)
            await p.goto(url,wait_until='networkidle');await capture_source(p,out,{})
            await p.locator('#play').click();await p.wait_for_load_state('networkidle')
            result=await merge_runtime_assets(p,out);await b.close();return result
    try:result=asyncio.run(run())
    finally:server.shutdown()
    assert result['added']==1 and (out/'root/interaction.wav').read_bytes()==b'RIFF-public-frontend-audio'
    assert not any('private.json'in r['url']for r in json.loads((out/'SOURCE_MANIFEST.json').read_text())['resources'])
    assert not (tmp_path/'app').exists()


def finding(rule, detail, width=None, selector="a", heal="a { color: red }"):
    return QaFailure(test=3, rule=rule, selector=selector, detail=detail, viewport=width, heal=heal)


def test_only_what_the_copy_adds_to_the_originals_findings_counts():
    original = QaReport(tests=[QaTest(test=3, name="b", checked=4, failures=[
        finding("tap-target", "vùng bấm “EN” 83×36px", 375, "#a1"), finding("shadow", "bóng đổ nặng (blur 32px)")])])
    copy = QaReport(tests=[QaTest(test=3, name="b", checked=4, failures=[
        finding("tap-target", "vùng bấm “EN” 82×36px", 375, "#zz"),  # the same, measured again
        finding("shadow", "bóng đổ nặng (blur 35px)"),
        finding("shadow", "bóng đổ nặng (blur 20px)"),  # one more than the original has
        finding("tap-target", "vùng bấm “Gửi” 20×20px", 375),
        finding("tap-target", "vùng bấm “EN” 83×36px", 768)])])
    judged = copy.against(original)
    assert [f.detail for f in judged.failures] == ["bóng đổ nặng (blur 20px)", "vùng bấm “Gửi” 20×20px", "vùng bấm “EN” 83×36px"]
    assert len(judged.inherited) == 2 and not judged.passed
    assert not any(f.heal or f.reading for f in judged.failures)  # a saved page is never restyled
    assert original.against(original).passed
    # a second audit confirms what is real: what shows only once is not held against the build
    again = QaReport(tests=[QaTest(test=3, name="b", checked=4, failures=[finding("tap-target", "vùng bấm “Gửi” 21×20px", 375)])])
    assert [f.detail for f in judged.confirmed_by(again.against(original)).failures] == ["vùng bấm “Gửi” 20×20px"]


BASE = """<!doctype html><html lang=vi><head><meta charset=utf-8><title>t</title><style>body{margin:0;font:16px/1.5 sans-serif}
section{padding:48px;height:600px} p{color:#bbb}</style></head><body><section data-swarm-section="hero"><h1>Trang</h1>
<p>Chữ nhạt của chính trang gốc</p>EXTRA</section></body></html>"""


def test_master_qa_of_a_saved_page_is_judged_against_the_original(tmp_path):
    for name, extra in (("original", ""), ("copy", '<img src="/gone.png" alt="ảnh" width="40" height="40">')):
        (tmp_path / name).mkdir()
        (tmp_path / name / "index.html").write_text(BASE.replace("EXTRA", extra), encoding="utf-8")
    runtime = LocalBuildRuntime(tmp_path / "ws", headed=False, motion=False)
    servers = [serve(tmp_path / "original"), serve(tmp_path / "copy")]
    spec = SimpleNamespace(typography=None)

    async def run():
        s = runtime._s("s1")
        try:
            await runtime._open_window(s, "s1", servers[1][1])
            s.url, s.source_snapshot, s.source_url = servers[1][1], True, servers[0][1]
            report = await runtime.master_qa("s1", spec)
            same = QaReport(tests=report.tests)
            s.url = servers[0][1]  # a copy with nothing of its own
            await s.page.goto(s.url)
            clean = await runtime.master_qa("s1", spec)
            return same, report.inherited, clean
        finally:
            await runtime.close("s1")

    try:
        report, inherited, clean = asyncio.run(run())
    finally:
        for server, _ in servers:
            server.shutdown()
    assert "broken-image" in {f.rule for f in report.failures}
    assert any(f.rule == "contrast" for f in inherited) and not any(f.rule == "contrast" for f in report.failures)
    assert clean.passed and clean.inherited


def test_a_measured_page_has_its_lazy_pictures_loaded(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "dot.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>', encoding="utf-8")
    (tmp_path / "p" / "index.html").write_text(
        '<!doctype html><body style="margin:0"><div style="height:9000px"></div><img loading="lazy" src="dot.svg" width="10" height="10">',
        encoding="utf-8")
    runtime = LocalBuildRuntime(tmp_path / "ws", headed=False, motion=False)
    server, url = serve(tmp_path / "p")

    async def run():
        s = runtime._s("s1")
        try:
            await runtime._open_window(s, "s1", url)
            before = await s.page.evaluate("document.images[0].complete")
            await runtime._at_top(s)
            return before, await s.page.evaluate("[document.images[0].naturalWidth, scrollY]")
        finally:
            await runtime.close("s1")

    try:
        before, after = asyncio.run(run())
    finally:
        server.shutdown()
    assert before is False and after == [10, 0]


def test_the_pages_a_button_leads_to_are_read_from_the_effect_check():
    controls = [{"action": {"kind": "internal", "target": "/login"}}, {"action": {"kind": "internal", "target": "/login"}},
                {"action": {"kind": "internal", "target": "/gone", "broken": 404}}, {"action": {"kind": "internal", "target": "/"}},
                {"action": {"kind": "external", "target": "x.test"}}, {"action": {"kind": "toggle"}}, {}]
    assert linked_targets(controls) == ["/login"]


def test_files_of_a_linked_page_are_saved_at_their_own_paths(tmp_path):
    site = tmp_path / "site"
    (site / "assets").mkdir(parents=True)
    # a single-page app: every address serves the same document, which draws by its path
    (site / "index.html").write_text("""<!doctype html><body><div data-swarm-id=r></div><script>
if (location.pathname === "/login") document.body.innerHTML =
  '<img src="/assets/logo.svg"><img src="/assets/nowhere.png">';</script>""", encoding="utf-8")
    (site / "assets" / "logo.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")

    class Spa(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def translate_path(self, path):
            return super().translate_path("/index.html" if path == "/login" else path)

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Spa, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    out = tmp_path / "ws" / "s1" / "artifacts" / "source"

    async def run():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle")
            snapshot = await capture_source(page, out, {})
            await browser.close()
        return snapshot, await capture_linked(url, ["/login"], out, snapshot)

    try:
        before, (snapshot, added) = asyncio.run(run())
    finally:
        server.shutdown()
    assert not (before["assets"]) and added == 1 and snapshot["linked"] == ["/login"]
    assert (out / "root/assets/logo.svg").is_file()
    assert any(f["url"].endswith("/assets/nowhere.png") and f["reason"] == "HTTP 404" for f in snapshot["failures"])
    # the rebuilt app serves it where the linked page asks for it, and forgives what the original lacks too
    runtime = LocalBuildRuntime(tmp_path / "ws", headed=False)
    runtime.use_source_snapshot("s1", snapshot, [])
    assert (runtime._s("s1").workspace.root / "public/assets/logo.svg").is_file()
    assert "/assets/nowhere.png" in runtime._s("s1").source_missing


MARQUEE = """<!doctype html><style>body{margin:0}section{height:400px;overflow:hidden;position:relative}
.col{animation:up 1s linear infinite}p{margin:0;height:100px}@keyframes up{to{transform:translateY(-400px)}}</style>
<section data-swarm-section="wall"><div class="col"><p>Một</p><p>Hai</p><p>Ba</p><p>Bốn</p></div></section>"""


def test_moving_columns_are_measured_in_one_place_and_keep_moving():
    async def run():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width": 800, "height": 600})
            await page.set_content(MARQUEE)
            readings = []
            for _ in range(3):
                await page.wait_for_timeout(230)  # the column is somewhere else every time
                raw = await page.evaluate(cmp.COMPONENTS_JS, {"boxes": [], "built": True, "limit": 60})
                readings.append([c["y"] for c in raw["comps"]["wall"]])
            running = await page.evaluate("document.getAnimations().map(a => a.playState)")
            await browser.close()
            return readings, running

    readings, running = asyncio.run(run())
    assert readings[0] == [0, 100, 200, 300] and readings.count(readings[0]) == 3
    assert running == ["running"]


def test_a_saved_page_is_measured_by_the_reader_that_read_the_original(tmp_path, monkeypatch):
    asked = []

    async def reader(url):
        asked.append(url)
        return SimpleNamespace(components={"hero": []}, boxes={"hero": {"top": 0}})

    monkeypatch.setattr(runtime_module, "analyse_reference", reader)
    runtime = LocalBuildRuntime(tmp_path, headed=False)

    async def run():
        s = runtime._s("s1")
        s.source_snapshot, s.url, s.page = True, "http://localhost:3001/", SimpleNamespace(is_closed=lambda: False)
        return await runtime.measure_built("s1")

    assert asyncio.run(run()) == ({"hero": []}, {"hero": {"top": 0}}) and asked == ["http://localhost:3001/"]

