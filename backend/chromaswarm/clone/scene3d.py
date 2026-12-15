"""Clone: capture frontend canvases at B2 for reconstruction and subsequent visual verification.

Each canvas measured by the effect check (motion_check.Model3D) becomes one of:

* `three` — a Three.js scene. An init script, run before the page's own scripts, defines
  `window.__THREE_DEVTOOLS__`: Three.js announces every WebGLRenderer it creates there (even bundled), and the
  renderer's `render(scene, camera)` is wrapped to learn which scene and camera each canvas draws. Saved:
  `scene.json` (scene.toJSON(): objects, geometries, materials incl. shader code, textures as data URLs,
  lights), `camera.json`, `renderer.json` (tone mapping, exposure, colour space, clear colour, shadows) and
  `motion.json` — every object's position / rotation / scale sampled for 4s (replayed as a loop) and how they
  move with the pointer (5 pointer positions, a linear fit).
* `spline` — a Spline scene: its `.splinecode` file (including self-hosted scenes), saved and loaded locally.
* `video` — anything else (hand-written WebGL, a 2D canvas, a scene with post-processing, an oversized scene):
  6s of the canvas recorded with `captureStream` + `MediaRecorder` (`loop.webm`), played as a muted loop.

What cannot come across: post-processing passes (that scene becomes a video), logic that runs every frame
(physics, shader uniforms driven by time), scroll-driven motion, scenes built at random on each load.
"""

from __future__ import annotations

import base64
import contextlib
import json
import logging
import re
import shutil
from pathlib import Path

from chromaswarm.clone.browser import launch_chromium
from playwright.async_api import async_playwright

from chromaswarm import frame

log = logging.getLogger(__name__)

LAUNCH_ARGS = []  # Prefer the native renderer; report unsupported GPU/codec behavior explicitly.
MAX_SCENE_BYTES = 30 * 1024 * 1024
SAMPLE_MS = 4000
STEP_MS = 100
VIDEO_MS = 6000
POINTER_AT = (("centre", 0.0, 0.0), ("left", -0.8, 0.0), ("right", 0.8, 0.0), ("top", 0.0, -0.8), ("bottom", 0.0, 0.8))
SAFE_ID = re.compile(r"^[a-z0-9-]{1,80}$")
SPLINE_URL = re.compile(r"^https?://[^\s\"'<>/]+/[^\s\"'<>?#]+\.splinecode(?:\?[^\s\"'<>#]*)?$", re.I)


def spline_source(info: dict, urls: list[str], canvas_count: int) -> str | None:
    """A viewer identifies its scene directly. Otherwise associate only an unambiguous single scene/canvas.

    Spline also announces a Three renderer: that must not force an export which loses its post-processing.
    """
    direct = info.get("spline")
    if direct and SPLINE_URL.fullmatch(direct):
        return direct
    unique = list(dict.fromkeys(u for u in urls if SPLINE_URL.fullmatch(u)))
    return unique[0] if canvas_count == 1 and len(unique) == 1 else None

INIT_JS = r"""(() => {
  if (window.__csScenes) return;
  const found = { pairs: [] };
  window.__csScenes = found;
  const hook = new EventTarget();
  hook.addEventListener("observe", (e) => {
    const r = e.detail;
    if (!r || !(r.isWebGLRenderer || r.isWebGPURenderer) || r.__csWrapped || typeof r.render !== "function") return;
    r.__csWrapped = true;
    const render = r.render;
    const pair = { renderer: r, scenes: new Map(), targetDraws: 0 };
    found.pairs.push(pair);
    r.render = function (scene, camera) {
      let target = false;
      try { target = !!(this.getRenderTarget && this.getRenderTarget()); } catch (e) {}
      // Drawn into a render target (counted: once at load is an environment map, every frame is post-processing).
      if (target) pair.targetDraws++;
      else if (scene && scene.isScene) {  // what reaches the screen
        const seen = pair.scenes.get(scene) || { camera, draws: 0 };
        seen.camera = camera;
        seen.draws++;
        pair.scenes.set(scene, seen);
      }
      return render.apply(this, arguments);
    };
  });
  try { Object.defineProperty(window, "__THREE_DEVTOOLS__", { value: hook, configurable: true }); } catch (e) {}
})();"""

# The pair (renderer + its main scene) drawing into the canvas at a measured box; the Spline scene, if any.
FIND_JS = r"""(box) => {
  const near = (c) => { const r = c.getBoundingClientRect(), top = r.top + scrollY;
    return Math.abs(top - box.top) <= 24 && Math.abs(r.left - box.left) <= 24
      && Math.abs(r.width - box.w) <= Math.max(16, box.w * 0.1) && Math.abs(r.height - box.h) <= Math.max(16, box.h * 0.1); };
  const canvas = [...document.querySelectorAll("canvas")].find(near);
  if (!canvas) return null;
  const q = canvas.getBoundingClientRect();
  const rect = { x: q.left, y: q.top, w: q.width, h: q.height };
  const pairs = (window.__csScenes || { pairs: [] }).pairs;
  const pair = pairs.findIndex(p => p.renderer.domElement === canvas);
  const viewer = canvas.closest("spline-viewer");
  return { pair, rect, spline: viewer ? viewer.getAttribute("url") : null };
}"""

_MAIN = r"""const main = (p) => { let best = null, n = -1;
  for (const [scene, seen] of p.scenes) { let k = 0; scene.traverse(() => k++);
    if (k > n && seen.camera) { best = { scene, camera: seen.camera }; n = k; } }
  return best; };"""

EXPORT_JS = r"""(i) => {
  """ + _MAIN + r"""
  const p = window.__csScenes.pairs[i], r = p.renderer, m = main(p);
  if (!m) return null;
  const clear = { r: 0, g: 0, b: 0, copy(c) { this.r = c.r; this.g = c.g; this.b = c.b; return this; } };
  let clearColor = null;
  try { r.getClearColor(clear); clearColor = [clear.r, clear.g, clear.b]; } catch (e) {}
  let objects = 0; m.scene.traverse(() => objects++);
  return {
    scene: JSON.stringify(m.scene.toJSON()), camera: JSON.stringify(m.camera.toJSON()), objects,
    settings: { toneMapping: r.toneMapping, toneMappingExposure: r.toneMappingExposure, outputColorSpace: r.outputColorSpace,
                pixelRatio: r.getPixelRatio(), referenceWidth: r.domElement.clientWidth, referenceHeight: r.domElement.clientHeight,
                clearColor, clearAlpha: r.getClearAlpha ? r.getClearAlpha() : 1,
                shadows: !!(r.shadowMap && r.shadowMap.enabled), shadowType: r.shadowMap ? r.shadowMap.type : undefined },
  };
}"""

# Every object's transform, sampled while the page plays; only what changed is kept.
SAMPLE_JS = r"""async ({ i, ms, step }) => {
  """ + _MAIN + r"""
  const m = main(window.__csScenes.pairs[i]);
  const list = []; m.scene.traverse(o => list.push(o)); if (!list.includes(m.camera)) list.push(m.camera);
  const objs = list.slice(0, 2000), frames = [], t0 = performance.now();
  while (performance.now() - t0 < ms) {
    frames.push({ t: (performance.now() - t0) / 1000,
                  v: objs.map(o => [...o.position.toArray(), ...o.quaternion.toArray(), ...o.scale.toArray()]) });
    await new Promise(r => setTimeout(r, step));
  }
  const tracks = [];
  objs.forEach((o, k) => {
    for (const [property, a, n] of [["position", 0, 3], ["quaternion", 3, 4], ["scale", 7, 3]]) {
      const first = frames[0].v[k].slice(a, a + n);
      if (!frames.some(f => f.v[k].slice(a, a + n).some((x, j) => Math.abs(x - first[j]) > 1e-4))) continue;
      tracks.push({ uuid: o.uuid, property, times: frames.map(f => Math.round(f.t * 1000) / 1000),
                    values: frames.flatMap(f => f.v[k].slice(a, a + n).map(x => Math.round(x * 1e5) / 1e5)) });
    }
  });
  return { duration: frames.length ? frames[frames.length - 1].t : 0, tracks: tracks.slice(0, 400) };
}"""

POSE_JS = r"""(i) => {
  """ + _MAIN + r"""
  const m = main(window.__csScenes.pairs[i]);
  const out = {}; const list = []; m.scene.traverse(o => list.push(o)); if (!list.includes(m.camera)) list.push(m.camera);
  for (const o of list.slice(0, 2000)) out[o.uuid] = { position: o.position.toArray(), rotation: [o.rotation.x, o.rotation.y, o.rotation.z] };
  return out;
}"""

RECORD_JS = r"""async ({ box, ms }) => {
  const canvas = [...document.querySelectorAll("canvas")].find(c => { const r = c.getBoundingClientRect();
    return Math.abs(r.top + scrollY - box.top) <= 24 && Math.abs(r.width - box.w) <= Math.max(16, box.w * 0.1); });
  if (!canvas || !canvas.captureStream || !window.MediaRecorder) return null;
  const type = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"].find(t => MediaRecorder.isTypeSupported(t));
  if (!type) return null;
  let stream;
  try { stream = canvas.captureStream(30); } catch (e) { return null; }  // a tainted canvas cannot be recorded
  const rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 4000000 });
  const chunks = []; rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
  const done = new Promise(r => { rec.onstop = r; });
  rec.start(500);
  await new Promise(r => setTimeout(r, ms));
  rec.stop(); await done;
  const buf = new Uint8Array(await new Blob(chunks, { type: "video/webm" }).arrayBuffer());
  let s = ""; for (let k = 0; k < buf.length; k += 0x8000) s += String.fromCharCode(...buf.subarray(k, k + 0x8000));
  return btoa(s);
}"""


def pointer_fit(poses: dict[str, dict], moving: set[tuple[str, str]], eps: float = 1e-3) -> list[dict]:
    """How objects follow the pointer: value = base + dx·x + dy·y (x, y in -1..1 across the canvas), from poses at
    the centre / left / right / top / bottom. Properties the object animates by itself are left to the replay."""
    c, left, right, top, bottom = (poses[k] for k in ("centre", "left", "right", "top", "bottom"))
    out = []
    for uuid, base in c.items():
        for prop in ("position", "rotation"):
            if (uuid, "quaternion" if prop == "rotation" else prop) in moving:
                continue
            try:
                dx = [(right[uuid][prop][k] - left[uuid][prop][k]) / 1.6 for k in range(3)]
                dy = [(bottom[uuid][prop][k] - top[uuid][prop][k]) / 1.6 for k in range(3)]
            except (KeyError, IndexError, TypeError):
                continue
            if max(map(abs, dx + dy)) > eps:
                out.append({"uuid": uuid, "property": prop, "dx": [round(v, 5) for v in dx], "dy": [round(v, 5) for v in dy]})
    return out[:200]


TARGETS_JS = "(i) => window.__csScenes.pairs[i].targetDraws"


async def _three(page, i: int, rect: dict, folder: Path, sample_ms: int) -> dict | None:
    # Still drawing into render targets frame after frame (not just an environment map at load): post-processing
    # or live reflections, which the scene JSON cannot carry.
    before = await page.evaluate(TARGETS_JS, i)
    await page.wait_for_timeout(600)
    if await page.evaluate(TARGETS_JS, i) - before > 3:
        log.info("scene draws into render targets every frame (post-processing): recorded as video instead")
        return None
    data = await page.evaluate(EXPORT_JS, i)
    if not data:
        return None
    if len(data["scene"]) > MAX_SCENE_BYTES:
        log.info("scene too large (%d bytes): recorded as video instead", len(data["scene"]))
        return None
    motion = await page.evaluate(SAMPLE_JS, {"i": i, "ms": sample_ms, "step": STEP_MS})
    poses = {}
    for name, px, py in POINTER_AT:
        await page.mouse.move(rect["x"] + rect["w"] * (0.5 + px / 2), rect["y"] + rect["h"] * (0.5 + py / 2), steps=6)
        await page.wait_for_timeout(700)
        poses[name] = await page.evaluate(POSE_JS, i)
    await page.mouse.move(2, 2)
    moving = {(t["uuid"], t["property"]) for t in motion["tracks"]}
    motion["pointer"] = pointer_fit(poses, moving)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "scene.json").write_text(data["scene"], encoding="utf-8")
    (folder / "camera.json").write_text(data["camera"], encoding="utf-8")
    (folder / "renderer.json").write_text(json.dumps(data["settings"]), encoding="utf-8")
    (folder / "motion.json").write_text(json.dumps(motion), encoding="utf-8")
    return {"kind": "three", "files": ["scene.json", "camera.json", "renderer.json", "motion.json"],
            "objects": data["objects"], "tracks": len(motion["tracks"]), "pointer": len(motion["pointer"])}


async def _video(page, box: dict, folder: Path, ms: int) -> dict | None:
    b64 = await page.evaluate(RECORD_JS, {"box": box, "ms": ms})
    if not b64:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "loop.webm").write_bytes(base64.b64decode(b64))
    return {"kind": "video", "files": ["loop.webm"]}


async def capture_scenes(url: str, models: list[dict], out_dir: Path, *, sample_ms: int = SAMPLE_MS,
                         video_ms: int = VIDEO_MS, experience: str | None = None) -> list[dict]:
    """The user's own page: each measured canvas captured as a Three.js scene, a Spline scene or a video loop."""
    out_dir.mkdir(parents=True, exist_ok=True)
    splines: list[str] = []
    found: list[dict] = []
    async with async_playwright() as pw:
        browser = await launch_chromium(pw,args=LAUNCH_ARGS)
        try:
            context = await browser.new_context(viewport=frame.viewport())
            await context.add_init_script(script=INIT_JS)
            page = await context.new_page()
            page.on("request", lambda r: splines.append(r.url) if SPLINE_URL.match(r.url) else None)
            from chromaswarm.clone.reference_page import open_reference
            ref = await open_reference(page, url, expected=experience, timeout=600)
            await ref.read(lambda: page.evaluate('document.title'))
            initial = dict(ref.state)
            for m in models:
                mid = str(m.get("id") or "")
                if not SAFE_ID.match(mid):
                    continue
                box = {"top": m.get("top", 0), "left": m.get("left", 0), "w": m.get("w", 0), "h": m.get("h", 0)}
                await page.evaluate("(y) => scrollTo(0, y)", max(0, box["top"] - 120))
                await page.wait_for_timeout(800)
                info = await page.evaluate(FIND_JS, box)
                if not info:
                    continue
                folder = out_dir / mid
                shutil.rmtree(folder, ignore_errors=True)
                entry = None
                spline = spline_source(info, splines, await page.locator("canvas").count())
                try:
                    if spline:
                        with contextlib.suppress(Exception):
                            response = await context.request.get(spline, timeout=20000)
                            if response.ok and int(response.headers.get("content-length") or 0) <= MAX_SCENE_BYTES:
                                data = await response.body()
                                if data and len(data) <= MAX_SCENE_BYTES:
                                    folder.mkdir(parents=True, exist_ok=True)
                                    (folder / "scene.splinecode").write_bytes(data)
                                    entry = {"kind": "spline", "url": spline, "files": ["scene.splinecode"]}
                    if entry is None and info["pair"] >= 0:
                        entry = await _three(page, info["pair"], info["rect"], folder, sample_ms)
                    if entry is None:
                        entry = await _video(page, box, folder, video_ms)
                except Exception as e:  # noqa: BLE001 — one canvas never stops the others
                    log.warning("capturing %s failed: %s", mid, e)
                    with contextlib.suppress(Exception):
                        entry = await _video(page, box, folder, video_ms)
                if entry:
                    found.append({"id": mid, **entry})
            await ref.assert_same(initial)
        finally:
            await browser.close()
    return found
