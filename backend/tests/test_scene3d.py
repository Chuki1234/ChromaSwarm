"""Clone canvases / 3D: labelled frames at the measured place (someone else's page) and captured scenes rebuilt
(the user's own page) — developer/scene3d.py, clone/scene3d.py, CloneSpec `model` items, the B2 / B3 flow."""

import asyncio
import base64
import json
import re

from chromaswarm.agents.planner import Section
from chromaswarm.clone.motion_check import Model3D, MotionReport
from chromaswarm.clone.scene3d import capture_scenes, pointer_fit, spline_source
from chromaswarm.developer import scene3d
from chromaswarm.state_machine.graph import Deps, PipelineRunner
from test_clone import PROMPT, drive, fake_reader

FRONT = {"id": "hero-3d-1", "section": "hero", "x": 720, "y": 40, "w": 640, "h": 480, "behind": False, "fixed": False,
         "webgl": True, "animating": True, "pointer": True, "colour": "#3366ff", "mode": "frame"}
BACK = {**FRONT, "id": "hero-3d-2", "x": 0, "y": 0, "w": 1440, "h": 800, "behind": True, "pointer": False}


def section(*models):
    return Section(id="hero", name="Hero", structure="split-7-5", content="x", models=list(models))


def test_frames_sit_at_the_measured_place_and_size():
    back, front, css = scene3d.layers(section(FRONT, BACK), '[data-swarm-section="hero"]')
    assert 'data-m3d="hero-3d-1"' in front and 'data-m3d="hero-3d-2"' in back
    assert "3D · 640×480" in front and "Tự chuyển động" in front and "Theo chuột" in front
    assert 'role="img"' in front and "Khung giữ chỗ: mô hình 3D 640×480" in front
    assert 'aria-hidden="true"' in back  # a background under the words: decorative
    desktop = re.search(r"min-width: 1200px\) \{ \[data-swarm-section=\"hero\"\] \.m3d-0 \{ ([^}]*)\}", css).group(1)
    assert "left: 50.000%" in desktop and "top: 40px" in desktop and "width: 44.444%" in desktop
    assert "height: 480px" in desktop and "z-index: 1" in desktop and "position: absolute" in desktop
    assert "z-index: -1" in css.split(".m3d-1 {", 2)[2]  # the background frame stays behind the content
    assert "aspect-ratio: 640 / 480" in css and "#3366ff" in css  # phones: own aspect ratio; measured colour
    assert '[data-swarm-section="hero"] { position: relative; isolation: isolate; }' in css


def test_layers_go_into_the_sections_root_whatever_renderer_made_it():
    code = ('export function HeroSection() {\n  return (\n    <section data-swarm-section="hero" className="s">\n'
            '      <div className="container"><h1>Tiêu đề</h1></div>\n    </section>\n  );\n}\n')
    out = scene3d.inject(code, section(FRONT, BACK))
    head = out.index('<section data-swarm-section="hero" className="s">')
    assert head < out.index('data-m3d="hero-3d-2"') < out.index("<h1>") < out.index('data-m3d="hero-3d-1"') < out.index("</section>")
    assert "<style>" in out and "ThreeScene" not in out
    scene = {**FRONT, "mode": "scene", "scene": {"id": "hero-3d-1", "kind": "three", "files": ["scene.json"]}}
    out = scene3d.inject('"use client";\n\n' + code, section(scene))
    assert out.startswith('"use client";\nimport { ThreeScene } from "@/components/ThreeScene";\n')
    assert '<ThreeScene src="/3d/hero-3d-1"' in out
    video = {**FRONT, "mode": "scene", "scene": {"kind": "video"}}
    assert 'src="/3d/hero-3d-1/loop.webm" autoPlay muted loop playsInline' in scene3d.inject(code, section(video))
    # A Spline URL that is not https stays a frame (nothing else is loaded into the page).
    spline = {**FRONT, "mode": "scene", "scene": {"kind": "spline", "url": "javascript:alert(1)"}}
    assert "SplineScene" not in scene3d.inject(code, section(spline)) and "m3d-frame" in scene3d.inject(code, section(spline))
    assert scene3d.inject(code, section()) == code


def test_three_and_spline_are_installed_only_when_a_scene_needs_them():
    assert scene3d.dependencies(set()) == ({}, {})
    deps, dev = scene3d.dependencies({"three"})
    assert deps == {"three": scene3d.THREE_VERSION} and dev == {"@types/three": scene3d.THREE_VERSION}
    assert "@splinetool/react-spline" in scene3d.dependencies({"spline"})[0]
    assert [f.path for f in scene3d.component_files({"three", "video"})] == ["components/ThreeScene.tsx"]
    frames = section(FRONT)
    assert scene3d.scenes_needed([frames]) == set()
    assert scene3d.scenes_needed([section({**FRONT, "mode": "scene", "scene": {"kind": "three"}})]) == {"three"}


def test_self_hosted_spline_is_preferred_to_a_lossy_three_export_only_when_unambiguous():
    url = "https://resend.com/static/cube.splinecode?v=1"
    assert spline_source({"pair": 0}, [url, url], 1) == url  # Spline's renderer is also Three.js
    assert spline_source({"pair": 0}, [url], 2) is None
    assert spline_source({"spline": url}, [url, "https://other.test/x.splinecode"], 2) == url
    assert spline_source({}, ["javascript:bad.splinecode", "https://x.test/a.splinecode.js"], 1) is None
    model = {**FRONT, "mode": "scene", "scene": {"kind": "spline", "url": url, "files": ["scene.splinecode"]}}
    assert 'scene="/3d/hero-3d-1/scene.splinecode"' in scene3d.scene_jsx(model, 0)


def test_a_self_hosted_spline_file_is_saved_with_its_binary_bytes(tmp_path):
    from test_source_snapshot import serve
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text('''<!doctype html><body style="margin:0"><canvas width="640" height="480"></canvas>
<script>fetch('/cube.splinecode');</script>''')
    data = b"\x00\xffspline-fixture"
    (site / "cube.splinecode").write_bytes(data)
    server, url = serve(site)
    try:
        found = asyncio.run(capture_scenes(url, [{"id": "hero-3d-1", "top": 0, "left": 0, "w": 640, "h": 480}], tmp_path / "scenes"))
    finally:
        server.shutdown()
    assert found == [{"id": "hero-3d-1", "kind": "spline", "url": url + "cube.splinecode", "files": ["scene.splinecode"]}]
    assert (tmp_path / "scenes/hero-3d-1/scene.splinecode").read_bytes() == data


def test_pointer_response_is_a_linear_fit_and_self_motion_is_left_to_the_replay():
    def pose(px, py):
        return {"cube": {"position": [0, 0, 0], "rotation": [0.2 * py, 0.4 * px, 0]},
                "spin": {"position": [px, 0, 0], "rotation": [0, 0, 0]}}
    poses = {"centre": pose(0, 0), "left": pose(-0.8, 0), "right": pose(0.8, 0), "top": pose(0, -0.8), "bottom": pose(0, 0.8)}
    fit = pointer_fit(poses, moving={("spin", "position")})
    assert fit == [{"uuid": "cube", "property": "rotation", "dx": [0.0, 0.4, 0.0], "dy": [0.2, 0.0, 0.0]}]


def models_check(owned_scene):
    async def check(url, boxes):
        m = Model3D(section="hero", top=120, left=720, w=640, h=480, webgl=True, animating=True, motion=0.2, pointer=True,
                    colour="#3366ff", dark=False, how="Mô hình 3D (WebGL) 640×480px", id="hero-3d-1", x=720, y=40)
        return MotionReport(has_motion=True, models=[m], items=[])
    calls = []

    async def capture(url, models, out):
        calls.append([m["id"] for m in models])
        return [{"id": "hero-3d-1", "kind": "three", "files": ["scene.json"]}] if owned_scene else []
    return check, capture, calls


def hero(p):
    return next(s for s in p.clone.sections if s["id"] == "hero")


def test_every_pages_scene_is_captured_and_rebuilt_without_asking(tmp_path):
    check, capture, calls = models_check(owned_scene=True)
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader(), motion_check=check, scene_capture=capture))
    snap = asyncio.run(drive(runner, "m1", ["clone", {"url": "https://gom-moc.vn", "prompt": PROMPT}]))
    p = snap["pipeline"]
    assert calls == [["hero-3d-1"]] and snap["question"]["kind"] == "approval"
    model = hero(p)["models"][0]
    assert model["mode"] == "scene" and model["scene"]["kind"] == "three"
    assert next(i for i in p.clone.spec["items"] if i["kind"] == "model")["action"] == "copy"


def test_a_canvas_that_could_not_be_captured_keeps_a_labelled_frame(tmp_path):
    check, capture, calls = models_check(owned_scene=False)
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader(), motion_check=check, scene_capture=capture))
    p = asyncio.run(drive(runner, "m2", ["clone", {"url": "https://gom-moc.vn", "prompt": PROMPT}]))["pipeline"]
    assert calls == [["hero-3d-1"]] and p.clone.scenes == []
    item = next(i for i in p.clone.spec["items"] if i["kind"] == "model")
    assert item["action"] == "replace" and item["data"]["x"] == 720 and "khung có nhãn" in item["replace_with"]
    assert hero(p)["models"][0]["mode"] == "frame" and hero(p)["models"][0]["w"] == 640


def test_measured_section_keeps_only_the_room_of_a_canvas_its_3d_layer_draws():
    from chromaswarm.clone.components import Comp
    from chromaswarm.developer.content import build_copy
    from chromaswarm.developer.measured import SLOT, _Render
    from chromaswarm.developer.nextjs import _js
    from chromaswarm.state_machine.pipeline_state import PipelineState
    s = section(FRONT)
    copy = build_copy(PipelineState(session_id="t")).model_copy(update={"images": []})
    r = _Render(s, copy, _js)
    canvas = Comp(kind="image", x=720, y=40, w=640, h=480, media="canvas")
    other = Comp(kind="image", x=40, y=600, w=300, h=200, media="canvas")
    assert r.picture_label(canvas) == SLOT and 'className="m-3d-slot"' in r.skeleton_img(canvas, SLOT)
    assert r.picture_label(other) == "3D · 300×200"
    assert r.picture_label(Comp(kind="image", x=0, y=0, w=320, h=240, media="img")) == "Ảnh · 320×240"


WEBGL_PAGE = """<!doctype html><html><body style="margin:0;background:#fff">
<section style="height:900px;position:relative"><h1 style="margin:0;padding:64px">Trang thử</h1>
<canvas id="c" width="640" height="480" style="position:absolute;left:720px;top:120px;width:640px;height:480px"></canvas></section>
<script>
const gl = document.getElementById("c").getContext("webgl", { preserveDrawingBuffer: false });
let t = 0;
(function frame() { t += 0.02; gl.clearColor(0.5 + 0.5 * Math.sin(t), 0.3, 0.8, 1); gl.clear(gl.COLOR_BUFFER_BIT);
  requestAnimationFrame(frame); })();
</script></body></html>"""


def test_a_hand_written_webgl_canvas_is_recorded_as_a_video_loop(tmp_path):
    """Real Chromium, no network: not a Three.js scene, so the canvas itself is recorded (WebM)."""
    page = tmp_path / "webgl.html"
    page.write_text(WEBGL_PAGE, encoding="utf-8")
    model = {"id": "page-3d-1", "top": 120, "left": 720, "w": 640, "h": 480, "webgl": True}
    found = asyncio.run(capture_scenes(page.as_uri(), [model], tmp_path / "scene3d", video_ms=1200))
    assert found == [{"id": "page-3d-1", "kind": "video", "files": ["loop.webm"]}]
    data = (tmp_path / "scene3d" / "page-3d-1" / "loop.webm").read_bytes()
    assert len(data) > 1000 and data[:4] == b"\x1a\x45\xdf\xa3"  # an EBML (WebM) header
    assert json.dumps(found) and base64  # serialisable for the pipeline state
