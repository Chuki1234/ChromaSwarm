"""Master's reference inventory: real DOM geometry, uncapped visits, honest visual labels and graph order."""
import asyncio
import json

from playwright.async_api import async_playwright

from chromaswarm.qa.reference_inspector import CONTEXT_HOOK, PROBE, inspect_page, reconstruction, semantic
from chromaswarm.playwright_engine.swarm import SwarmOverlay

SITE = """<!doctype html><style>
body{margin:0;font:16px/24px Arial}section{box-sizing:border-box;padding:32px;height:650px}
article{width:300px;padding:16px;border:1px solid #ddd;border-radius:12px}h1{font-size:42px;line-height:48px}
img{width:200px;height:160px;object-fit:contain;object-position:25% 50%}button{font:600 14px/20px Arial;padding:12px}
button:hover{background:rgb(255,0,0)}canvas{width:120px;height:90px}
</style><section data-swarm-section=hero><h1>Build your CV</h1><article data-component=ProductCard>
<img alt="Illustration" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='100' height='160'%3E%3Crect width='100' height='160' fill='white'/%3E%3Ctext x='10' y='25'%3ECV%3C/text%3E%3C/svg%3E">
<p>Professional CV template</p><button id=choose>Choose template <svg width=12 height=12><path d='M0 0L10 10'/></svg></button></article>
<button hidden>Hidden menu action</button></section>
<section data-swarm-section=scene><canvas aria-label="Drawing"></canvas><div id=shadow></div></section>
<script>document.querySelector('canvas').getContext('2d').fillRect(0,0,30,30);
document.querySelector('#shadow').attachShadow({mode:'open'}).innerHTML='<button>Shadow button</button>';</script>"""
BOXES = {"hero":{"top":0,"left":0,"width":900,"height":650},
         "scene":{"top":650,"left":0,"width":900,"height":650}}


def test_tiny_crop_payload_meets_vision_minimum_without_replacing_original_evidence():
    import cv2
    import numpy as np
    from chromaswarm.qa.reference_inspector import vision_image
    original = cv2.imencode('.jpg', np.full((2,16,3), 100, np.uint8))[1].tobytes()
    payload, info = vision_image(original)
    assert cv2.imdecode(np.frombuffer(original,np.uint8),1).shape[:2] == (2,16)
    assert cv2.imdecode(np.frombuffer(payload,np.uint8),1).shape[:2] == (12,96)
    assert info['original_height']==2 and info['height']==12 and info['scale']==6


class Vision:
    def complete_json(self, system, user, images, max_tokens):
        assert "untrusted" in system and all(i.startswith("data:image/jpeg;base64,") for i in images)
        return {"items":[{"id":i["id"],"subject":"Bản xem trước CV" if i["kind"]=="image" else "Khối Rubik",
                          "category":"cv" if i["kind"]=="image" else "rubiks_cube", "confidence":.92,
                          "dimension":"2d" if i["kind"]=="image" else "3d","colors":["#ffffff","bad"]}
                         for i in json.loads(user)]}


def test_master_measures_and_visits_leaf_components_including_shadow_dom(tmp_path):
    async def run():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width":900,"height":700})
            await page.add_init_script(CONTEXT_HOOK)
            # set_content does not run init scripts, unlike a real navigation
            await page.evaluate(CONTEXT_HOOK)
            await page.set_content(SITE)
            overlay = await SwarmOverlay.attach(page, instant=True)
            result = await inspect_page(page, BOXES, tmp_path, vision=Vision(), overlay=overlay)
            panel = await page.evaluate("() => window.__chromaSwarm.state()")
            await browser.close()
            return result,panel
    report,state = asyncio.run(run())
    assert report["status"] == "complete" and report["visited"] == report["total"] > 8
    assert [s["id"] for s in report["sections"]] == ["hero","scene"]
    items = [i for s in report["sections"] for i in s["components"]]
    img = next(i for i in items if i["kind"]=="image")
    assert img["box"]["width"] == 200 and img["box"]["height"] == 160
    assert img["media"]["natural_width"] == 100 and img["media"]["object_position"] == "25% 50%"
    assert img["media"]["semantic"]["category"] == "cv" and img["media"]["semantic"]["colors"] == ["#ffffff"]
    assert "Professional CV" in img["media"]["context"]
    assert (tmp_path/img["media"]["crop"]).is_file()
    assert next(i for i in items if i["name"]=="Build your CV")["style"]["font_size"] == "42px"
    assert any(i["name"]=="Shadow button" and i["visited"] for i in items)
    assert report["hidden_controls"] == 1 and report["shadow_roots"] == 1
    canvas = next(i for i in items if i["kind"]=="canvas")
    assert canvas["media"]["rendering"] == "2d"
    assert not canvas["media"]["reconstruction"]["threejs_candidate"]  # vision's cube claim cannot override runtime
    assert state["master"] and "read-geometry" in state["cursors"]
    assert json.loads((tmp_path/"inspection.json").read_text())["visited"] == report["total"]


def test_inventory_does_not_drop_buttons_after_260_and_does_not_call_vision_for_text(tmp_path):
    async def run():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width":900,"height":700})
            await page.set_content('<section data-swarm-section="hero">'+''.join(f'<button>Action {n}</button>' for n in range(275))+'</section>')
            result = await page.evaluate(PROBE,{"boxes":BOXES,"section":"hero"})
            await browser.close()
            return result
    assert sum(i["kind"]=="button" for i in asyncio.run(run())["items"]) == 275


def test_moving_components_are_frozen_and_offscreen_copies_are_reported_separately(tmp_path):
    async def run():
        async with async_playwright() as pw:
            browser=await pw.chromium.launch()
            page=await browser.new_page(viewport={"width":900,"height":700})
            await page.set_content('''<style>body{margin:0}.frame{position:relative;overflow:hidden;width:300px;height:200px}
              .moving{animation:slide 2s linear infinite}@keyframes slide{to{transform:translateX(30px)}}
              .clipped{position:absolute;left:500px}</style><section data-swarm-section=hero><div class=frame>
              <button class=moving>Moving button</button><button class=clipped>Clipped copy</button></div></section>''')
            d=await inspect_page(page,BOXES,tmp_path)
            await browser.close()
            return d
    d=asyncio.run(run())
    items=[i for s in d["sections"] for i in s["components"]]
    assert any(i["name"]=="Moving button" and i["visited"] for i in items)
    assert not any(i["name"]=="Clipped copy" for i in items)
    assert d["clipped_components"] and d["status"]=="complete"


def test_vision_validation_and_reconstruction_do_not_invent_3d_geometry():
    assert semantic({"category":"food","confidence":float('nan'),"subject":"x"}) is None
    assert semantic({"category":"food","confidence":2,"subject":"x"}) is None
    assert semantic({"category":"food","confidence":.4,"subject":"Unknown dish"})["status"] == "uncertain"
    assert not reconstruction({"kind":"image","media":{"semantic":{"dimension":"3d"}}})["threejs_candidate"]
    plan = reconstruction({"kind":"canvas","media":{"rendering":"webgl2","semantic":{"dimension":"3d"}}})
    assert plan["threejs_candidate"] and not plan["geometry_verified"]


def test_graph_runs_master_reference_pass_and_persists_before_build(tmp_path):
    from chromaswarm.state_machine.graph import Deps, PipelineRunner
    from tests.test_clone import drive, fake_reader, PROMPT
    calls = []
    async def inspect(url, boxes, out):
        calls.append(url)
        return {"url":url,"status":"complete","total":2,"visited":2,"sections":[
            {"id":"hero","total":2,"visited":2,"components":[]}],"limitations":[],"media":[]}
    runner = PipelineRunner(Deps(artifacts_root=tmp_path,clone_reader=fake_reader(),reference_inspector=inspect))
    snap = asyncio.run(drive(runner,"master1",["clone",{"url":"example.com","prompt":PROMPT}]))
    p = snap["pipeline"]
    assert calls == ["https://example.com"] and p.clone.inspection_checked
    assert p.clone.inspection["visited"] == 2 and "components" not in p.clone.inspection["sections"][0]
    assert "Master dò component" in p.clone.brief and (tmp_path/"master1/artifacts/MASTER_INSPECTION.md").is_file()


def test_partial_inspection_cannot_be_called_a_successful_clone():
    from tests.test_clone_verdict import _clone
    from chromaswarm.clone.verdict import judge
    from chromaswarm.state_machine.pipeline_state import PipelineState
    p = PipelineState(session_id="s",clone=_clone(),qa_passed=True)
    p.clone.inspection = {"status":"partial","total":10,"visited":9}
    v = judge(p,{"total":1,"passed":1,"pct":100,"sections":[]})
    assert v.status == "failed" and "chưa dò đủ" in v.title


def test_inspection_endpoint_serves_only_its_report_and_named_crops(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from chromaswarm import main
    monkeypatch.setattr(main,"WORKSPACES",tmp_path)
    folder=tmp_path/"s-test/artifacts/inspection"
    folder.mkdir(parents=True)
    (folder/"inspection.json").write_text('{"total":2}')
    (folder/"media-m1.jpg").write_bytes(b"jpeg")
    client=TestClient(main.app)
    assert client.get('/sessions/s-test/inspection/inspection.json').json()=={"total":2}
    assert client.get('/sessions/s-test/inspection/media-m1.jpg').headers['content-type']=='image/jpeg'
    assert client.get('/sessions/s-test/inspection/other.json').status_code==404
    assert client.get('/sessions/s-test/inspection/media-m2.jpg').status_code==404


def test_visible_components_do_not_recenter_the_page_for_every_worker(tmp_path):
    async def run():
        async with async_playwright() as pw:
            browser=await pw.chromium.launch()
            page=await browser.new_page(viewport={"width":900,"height":700})
            await page.set_content('<!doctype html><section data-swarm-section=hero>'+''.join(
                f'<button style="margin:4px">Action {i}</button>' for i in range(20))+'</section>')
            await page.evaluate('''() => {
              window.scrollRequests=0;const original=Element.prototype.scrollIntoView;
              Element.prototype.scrollIntoView=function(...args){window.scrollRequests++;return original.apply(this,args)};
            }''')
            overlay=await SwarmOverlay.attach(page,instant=True)
            result=await inspect_page(page,{"hero":{"top":0,"height":700,"left":0,"width":900}},tmp_path,overlay=overlay)
            count=await page.evaluate('scrollRequests')
            await browser.close()
            return result,count
    report,count=asyncio.run(run())
    assert report['status']=='complete' and report['visited']>=20
    assert count==0  # all targets fit in one viewport, including the section container
