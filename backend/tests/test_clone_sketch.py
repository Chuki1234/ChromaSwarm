"""Sketch step: drawing what was read, coverage against a screenshot, gaps measured again, rebuild vs reference."""

import asyncio

from chromaswarm.clone.sketch import add_found, compare_sketches, coverage, draw, occupancy, pieces_abs, regions

BOXES = {"hero": {"top": 0, "left": 0, "width": 1440, "height": 900, "bg": "#050505"}}
COMPS = {"hero": [{"kind": "heading", "x": 96, "y": 340, "w": 600, "h": 120, "fs": 60, "lh": 1.0},
                  {"kind": "button", "x": 96, "y": 600, "w": 190, "h": 48, "radius": 24},
                  {"kind": "image", "x": 0, "y": 0, "w": 1440, "h": 900}]}  # the hero's background picture


def test_sketch_draws_every_piece_and_marks_gaps():
    svg = draw(BOXES, COMPS, 900, gaps=[{"x": 860, "y": 100, "w": 560, "h": 700}])
    assert svg.startswith("<svg") and 'fill="#050505"' in svg
    assert svg.count('rx="18"') == 2  # two heading bars (120px at line height 60, bar = 0.6 x 60)
    assert "đọc thiếu" in svg


def test_a_background_picture_does_not_count_as_having_read_what_is_on_it():
    cells = occupancy(pieces_abs(BOXES, COMPS), 900, boxes=BOXES)
    right_column = {(c, r) for c in range(40, 58) for r in range(5, 30)}  # where the CV cards are
    content = right_column | {(5, 15)}
    pct, missing = coverage(content, cells)
    assert pct < 10 and missing == right_column
    gap = regions(missing)[0]
    assert gap["x"] == 40 * 24 and gap["w"] == 18 * 24


def test_pieces_found_in_a_gap_join_their_section_once():
    comps = {k: [dict(c) for c in v] for k, v in COMPS.items()}
    found = [{"kind": "image", "ax": 868, "ay": 200, "w": 275, "h": 350},
             {"kind": "text", "ax": 900, "ay": 260, "w": 120, "h": 12},  # a word inside that picture
             {"kind": "button", "ax": 96, "ay": 600, "w": 190, "h": 48}]  # already read
    assert add_found(BOXES, comps, found) == 1
    added = comps["hero"][-1]
    assert added["kind"] == "image" and added["x"] == 868 and added["y"] == 200 and added["found"]


def test_rebuild_sketch_is_scored_per_section():
    ref = {"hero": [{"kind": "heading", "x": 96, "y": 340, "w": 600, "h": 120, "fs": 60},
                    {"kind": "image", "x": 868, "y": 100, "w": 560, "h": 700}]}
    good = compare_sketches(BOXES, ref, BOXES, ref)
    empty_right = compare_sketches(BOXES, ref, BOXES, {"hero": ref["hero"][:1]})
    assert good["score"] == 100.0 and empty_right["sections"]["hero"] < 40


def test_graph_runs_the_sketch_pass_before_the_plan_and_uses_its_pieces(tmp_path):
    from chromaswarm.clone.motion_check import MotionReport
    from chromaswarm.state_machine.graph import Deps, PipelineRunner
    from tests.test_clone import PROMPT, drive, fake_reader

    async def motion(url, boxes):
        return MotionReport(has_motion=False)

    async def sketch(url, boxes, comps, out):
        comps = {**comps, "hero": [*comps.get("hero", []), {"kind": "image", "x": 868, "y": 100, "w": 275, "h": 350, "found": True}]}
        return {"coverage_before": 72.0, "coverage": 96.0, "gaps": 1, "remeasured": 1, "gaps_left": [], "pairs": ["ref-01.jpg"],
                "height": 900, "components": comps}

    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader(), motion_check=motion, sketch_check=sketch))
    snap = asyncio.run(drive(runner, "sk1", ["clone", {"url": "gom-moc.vn", "prompt": PROMPT, "owned": False}]))
    p = snap["pipeline"]
    assert p.step.value == "B7" and p.clone.sketched and p.clone.sketch["coverage"] == 96.0
    assert any(c.get("found") for c in p.clone.components["hero"])


def test_vision_answers_are_validated_and_laid_out_on_their_grid():
    from chromaswarm.clone.sketch import parse_vision, pieces_from_vision, placeholder
    assert parse_vision({"kind": "spaceship"}) is None and parse_vision("no") is None
    seen = parse_vision({"kind": "card", "count": 6, "layout": "grid", "rows": 3, "cols": 2, "note": "CV previews"})
    assert seen == {"kind": "card", "count": 6, "layout": "grid", "rows": 3, "cols": 2, "note": "CV previews"}
    gap = {"x": 860, "y": 100, "w": 576, "h": 700}
    cards = pieces_from_vision(gap, seen)
    assert len(cards) == 6 and cards[0]["ax"] == 860 and cards[1]["ax"] == 860 + 280 + 16  # (576 - 16) / 2 = 280
    assert all(c["kind"] == "card" and c["vision"] == "CV previews" for c in cards)
    row = parse_vision({"kind": "logo", "count": 5, "layout": "row"})
    assert row["rows"] == 1 and row["cols"] == 5 and pieces_from_vision(gap, row)[0]["kind"] == "image"
    assert placeholder(gap)[0]["w"] == 576 and placeholder(gap)[0]["media"] == "unknown"


def test_screenshots_are_compared_section_by_section():
    from chromaswarm.clone.sketch import compare_pixels
    ref_boxes = {"hero": {"top": 0, "height": 960}, "why": {"top": 960, "height": 480}}
    built_boxes = {"hero": {"top": 0, "height": 960}, "why": {"top": 1200, "height": 480}}  # pushed down 240px
    ref = {(c, r) for c in range(36, 58) for r in range(4, 30)} | {(c, 45) for c in range(4, 20)}  # hero cards + why text
    built = {(c, 55) for c in range(4, 20)}  # the cards are missing; why's text is there, 10 rows lower
    px = compare_pixels(ref, built, ref_boxes, built_boxes)
    assert px["sections"]["why"] == 100.0  # aligned at its own top: not penalised for moving down
    assert px["sections"]["hero"] == 0.0 and px["missing"][0]["sid"] == "hero" and px["missing"][0]["x"] == 36 * 24


def _tree(pieces):
    from chromaswarm.clone.components import comps
    from chromaswarm.clone.layout import build_tree
    return build_tree(comps(pieces), 1440)


def test_pictures_on_a_full_section_background_are_kept():
    tree = _tree([{"kind": "image", "x": 0, "y": 0, "w": 1440, "h": 900},
                  {"kind": "heading", "x": 96, "y": 344, "w": 672, "h": 120, "fs": 60},
                  {"kind": "image", "x": 868, "y": 30, "w": 275, "h": 348},
                  {"kind": "image", "x": 1161, "y": 265, "w": 275, "h": 348}])
    backs = [c for c in tree.children if c.kind.startswith("back-")]
    assert tree.kind == "layer" and len(backs) == 3  # the background and both cards on it
    assert tree.children[0].kind != "back-image"  # the heading flows in front


def test_overlapping_mockups_stack_instead_of_doubling_the_height():
    tree = _tree([{"kind": "heading", "x": 112, "y": 178, "w": 576, "h": 50, "fs": 40},
                  {"kind": "card", "x": 1001, "y": 96, "w": 235, "h": 295}, {"kind": "image", "x": 1002, "y": 97, "w": 233, "h": 293},
                  {"kind": "card", "x": 1070, "y": 128, "w": 210, "h": 264}, {"kind": "image", "x": 1071, "y": 129, "w": 208, "h": 262},
                  {"kind": "heading", "x": 136, "y": 608, "w": 325, "h": 28, "fs": 20}])
    stack = tree.children[0].children[1]
    assert stack.kind == "layer" and stack.h < 320  # one picture tall, not two
    assert tree.children[-1].y0 == 608  # the row below keeps its place


def test_a_header_floating_over_the_hero_is_kept_floating():
    from chromaswarm.agents.planner import Section
    from chromaswarm.developer.content import build_copy
    from chromaswarm.developer.nextjs import render_section
    from chromaswarm.state_machine.pipeline_state import PipelineState
    sec = Section(id="site-header", name="Header", structure="sticky-bar", content="x",
                  layout=[{"kind": "text", "x": 148, "y": 12, "w": 138, "h": 28, "fs": 20, "chars": 6},
                          {"kind": "button", "x": 1159, "y": 8, "w": 177, "h": 48, "fs": 16, "bg": "#16a34a", "color": "#ffffff", "chars": 11}],
                  layout_box={"top": 32, "left": 0, "width": 1440, "height": 64, "bg": "#07140b", "overlay": True})
    code = render_section(sec, build_copy(PipelineState(session_id="s", raw_prompt="x")), "clone", content={}).content
    assert "position: fixed !important; top: 32px" in code


def test_detailed_sketch_measures_each_line_and_text_only_card_and_small_icon(tmp_path):
    """FormCV regression: short centred last line, text-only reviews/FAQ, and 16px SVG icons."""
    from playwright.async_api import async_playwright
    from chromaswarm.clone.components import COMPONENTS_JS, comps as parse_comps
    from chromaswarm.clone.sketch import section_previews, trace_marks
    import base64
    import xml.etree.ElementTree as ET

    async def run():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            await page.set_content('''<style>body{margin:0;font:16px/24px Arial}p{margin:0}
            section{height:1100px}.sub{width:800px;margin:auto;text-align:center}
            .card{margin:40px 120px;width:400px;padding:24px;border:1px solid #ddd;border-radius:16px;background:#f7f7f7}
            </style><section><h2 style="text-align:center">Trusted by job seekers</h2>
            <p class="sub">Real experiences from people who used this tool to improve their work<br>and CVs.</p>
            <div class="card"><p>A real review with no image or heading. It still needs a visible card frame.</p><p>Person · Designer</p></div>
            <div class="card">Another text-only card with direct text nodes.</div>
            <div class="card" style="height:36px">Frequently asked question?
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24"><path d="M4 8 L12 16 L20 8" fill="none" stroke="currentColor"/></svg></div>
            <svg class="brand-logo" width="100" height="24" viewBox="0 0 100 24"><path d="M0 0 H20 V20 H0 Z"/><circle cx="32" cy="12" r="8"/></svg>
            <div style="width:600px;height:40px;overflow:hidden;position:relative">
              <div class="card" style="margin:0">A clipped review card must stop at its container boundary.</div>
              <div style="position:absolute;inset:0 0 auto;height:24px;z-index:10;background:linear-gradient(white,transparent)"></div>
            </div><div style="width:24px;height:24px;border-radius:50%;background:#ddd"></div>
            </section><footer style="height:400px;background:#111;color:#fff"><p style="font-size:120px;line-height:1">Mark</p></footer>''')
            boxes = {"reviews": {"top": 0, "left": 0, "width": 1440, "height": 1100},
                     "footer": {"top": 1100, "left": 0, "width": 1440, "height": 400, "bg": "#111111"}}
            raw = await page.evaluate(COMPONENTS_JS, {"boxes": [{"key": k, **v} for k, v in boxes.items()], "built": False, "limit": 260})
            measured = raw['comps']
            subtitle = next(c for c in measured['reviews'] if c['kind'] == 'text' and len(c['lines']) == 2 and c['align'] == 'center')
            assert subtitle['lines'][0]['w'] > subtitle['lines'][1]['w'] * 2
            centres = [q['x'] + q['w'] / 2 for q in subtitle['lines']]
            assert abs(centres[0] - centres[1]) < 1
            assert sum(c['kind'] == 'card' for c in measured['reviews']) == 4
            assert any(c['kind'] == 'card' and c['clip']['h'] < c['h'] for c in measured['reviews'])
            assert any(c.get('media') == 'shape' and c['radius'] == 12 for c in measured['reviews'])
            assert raw['boxes']['reviews']['sketch_overlays']
            assert any(c['kind'] == 'text' and c['chars'] == len('Another text-only card with direct text nodes.') for c in measured['reviews'])
            icon = next(c for c in measured['reviews'] if c.get('media_role') == 'icon')
            logo = next(c for c in measured['reviews'] if c.get('media_role') == 'logo')
            assert icon['w'] == 16 and icon['vector']['shapes'][0]['attrs']['fill'] == 'none'
            assert len(logo['vector']['shapes']) == 2
            assert parse_comps([subtitle])[0].model_dump()['lines'] == subtitle['lines']
            svg = draw(boxes, measured, 1500)
            bars = ET.fromstring(svg).findall('.//{http://www.w3.org/2000/svg}rect')
            for line in subtitle['lines']:
                assert any(abs(float(r.get('x','0')) - subtitle['x'] - line['x']) < 0.2
                           and abs(float(r.get('width','0')) - line['w']) < 0.2 for r in bars)
            shot = await page.screenshot(full_page=True, type='jpeg')
            await trace_marks(page, shot, boxes, measured)
            assert next(c for c in measured['footer'] if c['kind'] == 'heading')['vector']['shapes']
            crops = await section_previews(page, shot, svg, boxes, 1500, tmp_path)
            assert len(crops) == 2 and crops[0]['height'] == 1100 and crops[1]['top'] == 1100
            assert crops[0]['source'] != crops[0]['sketch']
            for c in crops:
                for key in ('source', 'sketch'):
                    encoded = base64.b64encode((tmp_path / c[key]).read_bytes()).decode()
                    size = await page.evaluate('src => new Promise(ok => {const i=new Image();i.onload=()=>ok([i.width,i.height]);i.src=src;})', 'data:image/jpeg;base64,' + encoded)
                    assert size == [1440, c['height']]
            await browser.close()
    asyncio.run(run())


def test_svg_geometry_cannot_inject_markup_or_external_resources():
    from chromaswarm.clone.sketch import _vector
    malicious = {'ax': 0, 'ay': 0, 'w': 24, 'h': 24, 'vector': {'viewBox': [0, 0, 24, 24], 'shapes': [
        {'tag': 'script', 'attrs': {'onload': 'alert(1)'}},
        {'tag': 'path', 'attrs': {'d': 'M0 0 L24 24', 'fill': 'url(https://example.com)', 'onclick': 'alert(1)'}}]}}
    svg = _vector(malicious, '#333')
    assert all(s not in svg for s in ('script', 'url(', 'onclick', 'https://'))


def test_section_artifact_routes_and_manifest_are_served_safely(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from chromaswarm import main
    monkeypatch.setattr(main, 'WORKSPACES', tmp_path)
    folder = tmp_path / 's-sketch' / 'artifacts' / 'sketch'
    folder.mkdir(parents=True)
    (folder / 'source-01.jpg').write_bytes(b'fixture-jpeg')
    (folder / 'outline-01.jpg').write_bytes(b'fixture-outline')
    (folder / 'manifest.json').write_text('{"section_previews": []}')
    with TestClient(main.app) as client:
        for name in ('source-01.jpg', 'outline-01.jpg'):
            response = client.get('/sessions/s-sketch/sketch/' + name)
            assert response.status_code == 200 and response.headers['content-type'] == 'image/jpeg'
        response = client.get('/sessions/s-sketch/sketch/manifest.json')
        assert response.json() == {'section_previews': []}
        assert response.headers['cache-control'] == 'no-store'
        assert client.get('/sessions/s-sketch/sketch/analysis.json').status_code == 404
        assert client.get('/sessions/s-sketch/sketch/source-99.jpg').status_code == 404
