"""Real Chromium + Three.js (from the CDN) + a Next.js app: a scene captured on a page and rebuilt by ThreeScene.

CHROMASWARM_E2E=1 uv run pytest -q tests/test_scene3d_e2e.py   (needs the network: three from jsdelivr and npm)
"""
import asyncio
import base64
import contextlib
import functools
import json
import os
import shutil
import socket
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.async_api import async_playwright

from chromaswarm.clone.motion_check import DIFF_JS
from chromaswarm.clone.scene3d import capture_scenes
from chromaswarm.clone.visual_audit import audit_urls
from chromaswarm.developer import scene3d
from chromaswarm.developer.nextjs import NEXT_VERSION, REACT_VERSION
from chromaswarm.developer.workspace import free_port

pytestmark = pytest.mark.skipif(os.environ.get("CHROMASWARM_E2E") != "1", reason="network + npm + Chromium; CHROMASWARM_E2E=1")

PAGE = """<!doctype html><html><body style="margin:0;background:#ffffff">
<script type="importmap">{"imports": {"three": "https://cdn.jsdelivr.net/npm/three@%(v)s/build/three.module.js"}}</script>
<script type="module">
import * as THREE from "three";
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(1);
renderer.setSize(640, 480);
renderer.setClearColor(0x0b1020, 1);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
// Deliberately different from canvas aspect: the rebuild must preserve the source projection.
const camera = new THREE.PerspectiveCamera(45, 2, 0.1, 100);
camera.position.set(0, 1.2, 5);
camera.lookAt(0, 0, 0);
scene.add(new THREE.AmbientLight(0xffffff, 0.4));
const sun = new THREE.DirectionalLight(0xffffff, 2.5); sun.position.set(3, 4, 5); scene.add(sun);
const group = new THREE.Group(); scene.add(group);
const cube = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.6, 1.6), new THREE.MeshStandardMaterial({ color: 0x4f7cff, roughness: 0.35 }));
group.add(cube);
const ring = new THREE.Mesh(new THREE.TorusGeometry(2.2, 0.06, 16, 96), new THREE.MeshStandardMaterial({ color: 0xff8a3d }));
ring.rotation.x = Math.PI / 2.4; scene.add(ring);
const SPIN = %(spin)s;
let px = 0, py = 0;
addEventListener("pointermove", (e) => { px = e.clientX / 640 * 2 - 1; py = e.clientY / 480 * 2 - 1; });
renderer.setAnimationLoop((t) => {
  if (SPIN) group.rotation.y = t / 1000 * 0.8;
  cube.rotation.x += (py * 0.5 - cube.rotation.x) * 0.2;
  cube.rotation.z += (px * 0.5 - cube.rotation.z) * 0.2;
  renderer.render(scene, camera);
});
</script></body></html>"""

APP_PAGE = """import { ThreeScene } from "@/components/ThreeScene";

export default function Page() {
  return <main><ThreeScene src="/3d/demo" className="box" label="Mô hình 3D thử" /></main>;
}
"""


@contextlib.contextmanager
def serve(folder):
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(folder))
    handler.log_message = lambda *a: None
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as httpd:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
        httpd.shutdown()


async def next_app(folder, captured):
    files = {
        "package.json": json.dumps({"private": True, "dependencies": {"next": NEXT_VERSION, "react": REACT_VERSION, "react-dom": REACT_VERSION,
                                                                       "three": scene3d.THREE_VERSION},
                                    "devDependencies": {"typescript": "^5", "@types/react": "^19", "@types/three": scene3d.THREE_VERSION}}),
        "tsconfig.json": json.dumps({"compilerOptions": {"target": "ES2020", "lib": ["dom", "esnext"], "jsx": "react-jsx", "module": "esnext",
                                                         "moduleResolution": "bundler", "strict": True, "noEmit": True, "skipLibCheck": True,
                                                         "isolatedModules": True, "esModuleInterop": True, "paths": {"@/*": ["./*"]}},
                                     "include": ["**/*.ts", "**/*.tsx"]}),
        "next.config.ts": 'export default { turbopack: { root: __dirname }, devIndicators: false };\n',
        "app/layout.tsx": ('export default function L({ children }: { children: React.ReactNode }) {\n'
                           '  return <html><body style={{ margin: 0, background: "#ffffff" }}>'
                           '<style>{".box{width:640px;height:480px}"}</style>{children}</body></html>;\n}\n'),
        "app/page.tsx": APP_PAGE,
    }
    for f in scene3d.component_files({"three"}):
        files[f.path] = f.content
    for path, content in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(content, encoding="utf-8")
    shutil.copytree(captured, folder / "public" / "3d" / "demo")
    if shared := os.environ.get('CHROMASWARM_E2E_NODE_MODULES'):
        # Reuse this test's own installed versions on storage-constrained developer machines.
        # Normal CI still installs the declared package.json dependencies.
        (folder/'node_modules').symlink_to(shared, target_is_directory=True)
        return
    proc = await asyncio.create_subprocess_exec("npm", "install", "--prefer-offline", "--no-audit", "--no-fund", cwd=folder,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await proc.communicate()
    assert proc.returncode == 0, out.decode()[-1500:]


async def shot(page) -> str:
    png = await page.screenshot(clip={"x": 0, "y": 0, "width": 640, "height": 480})
    return "data:image/png;base64," + base64.b64encode(png).decode()


def test_a_captured_threejs_scene_is_rebuilt_to_look_the_same(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "still.html").write_text(PAGE % {"v": scene3d.THREE_VERSION, "spin": "false"}, encoding="utf-8")
    (site / "spin.html").write_text(PAGE % {"v": scene3d.THREE_VERSION, "spin": "true"}, encoding="utf-8")
    model = {"id": "demo", "top": 0, "left": 0, "w": 640, "h": 480, "webgl": True}

    async def go():
        with serve(site) as base:
            spin = await capture_scenes(f"{base}/spin.html", [model], tmp_path / "spin", sample_ms=2000)
            still = await capture_scenes(f"{base}/still.html", [model], tmp_path / "still", sample_ms=1000)
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                ref = await browser.new_page(viewport={"width": 1440, "height": 900})
                await ref.goto(f"{base}/still.html")
                await ref.mouse.move(320, 240)
                await ref.wait_for_timeout(2500)
                reference = await shot(ref)
                await browser.close()
        app = tmp_path / "app"
        await next_app(app, tmp_path / "still" / "demo")
        port = free_port(3201)
        dev = await asyncio.create_subprocess_exec("npx", "next", "dev", "--webpack", "-p", str(port), cwd=app, start_new_session=True,
                                                   stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                page = await browser.new_page(viewport={"width": 1440, "height": 900})
                for _ in range(120):
                    with contextlib.suppress(Exception):
                        if (await page.goto(f"http://localhost:{port}/", timeout=60000)).status == 200:
                            break
                    await asyncio.sleep(1)
                await page.wait_for_selector(".box canvas", timeout=60000)
                await page.mouse.move(320, 240)
                await page.wait_for_timeout(2500)
                rebuilt = await shot(page)
                diff = await page.evaluate(DIFF_JS, [reference, rebuilt])
                await page.mouse.move(630, 470, steps=8)  # the rebuilt cube tilts with the pointer, as on the page
                await page.wait_for_timeout(2500)
                tilted = await shot(page)
                moved = await page.evaluate(DIFF_JS, [rebuilt, tilted])
                for name, src in (("reference", reference), ("rebuilt", rebuilt), ("tilted", tilted)):
                    (tmp_path / f"{name}.png").write_bytes(base64.b64decode(src.split(",", 1)[1]))
                await browser.close()
            # Foreground CV catches a wrong internal size even when a whole-canvas average looks close.
            with serve(site) as compare_base:
                visual = await audit_urls(f"{compare_base}/still.html", f"http://localhost:{port}/", tmp_path/'visual',
                                          targets=[{'selector':'canvas','kind':'three','scroll_y':0}],
                                          viewports=((1440,900),), checkpoints=(0,100,500), repeat_reference=True)
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(dev.pid, 15)
        return spin, still, diff, moved, visual

    spin, still, diff, moved, visual = asyncio.run(go())
    assert spin and spin[0]["kind"] == "three" and spin[0]["tracks"] >= 1  # the spinning group is replayed
    assert still[0]["kind"] == "three" and still[0]["pointer"] >= 1  # the cube follows the pointer
    motion = json.loads((tmp_path / "spin" / "demo" / "motion.json").read_text())
    assert motion["duration"] > 1 and any(t["property"] == "quaternion" for t in motion["tracks"])
    assert diff["diffs"][0] < 0.03, diff  # under 3% of the pixels differ between the page and its rebuild
    assert moved["diffs"][0] > 0.01, moved  # not two blank frames: the rebuild draws the cube and it follows the pointer
    measured = visual['targets'][0]
    # Export/rebuild can retain a small material rasterization difference. Require identical visible
    # geometry and tight photometry, and keep the strict verdict unverified unless pixels truly match.
    assert measured['repeatability']['exact_pixels'], visual
    assert all(f['passed'] and f['bbox_error_px'] == 0 and f['foreground_iou'] == 1
               and f['ssim'] >= .995 for f in measured['frames']), visual
    assert visual['status'] == ('passed' if measured['exact_pixels'] else 'unverified'), visual
