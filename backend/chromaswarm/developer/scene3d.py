"""Canvases and 3D scenes of a Clone, drawn at their measured place (CloneSpec `model` items -> Section.models).

* someone else's page (`mode: "frame"`): a labelled frame of exactly the measured size and place — dashed
  border, a soft fill in the measured dominant colour, "3D · 640×480" and what it does (moves on its own,
  follows the pointer). Nothing of the picture itself is used.
* the user's own page (`mode: "scene"`): the scene captured at B2 (clone/scene3d.py) rebuilt as it is —
  `ThreeScene` (Three.js: the scene JSON, its camera, renderer settings, the observed motion replayed and the
  pointer response), `SplineScene` (the same Spline scene file) or a looping video of the canvas.

Desktop (≥1200px): each one sits at its measured left / top / width / height inside its section; a canvas
under the section's words (or covering it) is a background, behind the content. Smaller screens: a
background stays behind (faded), a foreground one follows the content at its own aspect ratio.

`inject` puts the layers into a rendered section component (measured or template), so every kind of
section gets them without each template knowing about 3D.
"""

from __future__ import annotations

import json
import re

from chromaswarm import frame
from chromaswarm.agents.planner import Section
from chromaswarm.developer.nextjs import WorkspaceFile

THREE_VERSION = "0.180.0"
SPLINE_VERSIONS = {"@splinetool/react-spline": "4.2.0", "@splinetool/runtime": "2.0.184"}  # checked on npm 2026-11-30
POSITIONED = ("sticky-bar", "announcement-bar")  # roots that are already fixed / sticky: never made relative
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _colour(m: dict) -> str:
    c = str(m.get("colour") or "")
    return c if _HEX.match(c) else "#808080"


def _label(m: dict) -> str:
    kind = "3D" if m.get("webgl") else "Canvas"
    return f"{kind} · {int(m.get('w') or 0)}×{int(m.get('h') or 0)}"


def _spoken(m: dict) -> str:
    parts = [f"{'mô hình 3D' if m.get('webgl') else 'hình vẽ canvas'} {int(m.get('w') or 0)}×{int(m.get('h') or 0)}"]
    if m.get("animating"):
        parts.append("tự chuyển động")
    if m.get("pointer"):
        parts.append("phản ứng khi rê chuột")
    return ", ".join(parts)


MOVE_ICON = ('<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" '
             'strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-3-6.7" />'
             '<path d="M21 4v5h-5" /></svg>')
POINTER_ICON = ('<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" '
                'strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 4l7 17 2.5-7.5L21 11z" /></svg>')


def frame_jsx(m: dict, k: int) -> str:
    tags = [f'<span className="m3d-tag">{_label(m)}</span>']
    if m.get("animating"):
        tags.append(f'<span className="m3d-tag">{MOVE_ICON}Tự chuyển động</span>')
    if m.get("pointer"):
        tags.append(f'<span className="m3d-tag">{POINTER_ICON}Theo chuột</span>')
    a11y = 'aria-hidden="true"' if m.get("behind") else f'role="img" aria-label={json.dumps("Khung giữ chỗ: " + _spoken(m), ensure_ascii=False)}'
    return f'<div className="m3d m3d-{k} m3d-frame" data-m3d={json.dumps(m.get("id") or str(k))} {a11y}>{"".join(tags)}</div>'


def scene_jsx(m: dict, k: int) -> str:
    scene = m.get("scene") or {}
    label = json.dumps(_spoken(m), ensure_ascii=False)
    cls = f"m3d m3d-{k} m3d-scene"
    sid = re.sub(r"[^a-z0-9-]", "", str(m.get("id") or k))
    hidden = ' aria-hidden="true"' if m.get("behind") else ""
    if scene.get("kind") == "three":
        return f'<ThreeScene src="/3d/{sid}" className="{cls}" label={label} behind={{{str(bool(m.get("behind"))).lower()}}} />'
    if scene.get("kind") == "spline":
        if "scene.splinecode" in scene.get("files", []):
            return f'<SplineScene scene="/3d/{sid}/scene.splinecode" className="{cls}" label={label} />'
        if str(scene.get("url", "")).startswith("https://"):
            return f'<SplineScene scene={json.dumps(scene["url"])} className="{cls}" label={label} />'
    if scene.get("kind") == "video":
        return (f'<video className="{cls}" src="/3d/{sid}/loop.webm" autoPlay muted loop playsInline'
                f'{hidden if hidden else " aria-label=" + label} />')
    return frame_jsx(m, k)


def layers(section: Section, sel: str) -> tuple[str, str, str]:
    """(JSX behind the content, JSX after it, CSS) for the section's canvases, or empty strings."""
    if not section.models:
        return "", "", ""
    back, front = [], []
    css = [f"{sel} .m3d {{ box-sizing: border-box; pointer-events: none; overflow: hidden; }}",
           f"{sel} .m3d-frame {{ display: flex; flex-wrap: wrap; align-content: flex-end; justify-content: flex-end; gap: 8px; "
           "padding: 12px; border-radius: 12px; }",
           f"{sel} .m3d-tag {{ display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 999px; "
           "background: #111111; color: #ffffff; font: inherit; font-size: 12px; line-height: 1; letter-spacing: 0; }",
           f"{sel} .m3d-scene {{ display: block; object-fit: cover; }}",
           f"{sel} .m3d-scene canvas {{ display: block; width: 100% !important; height: 100% !important; }}"]
    if section.structure not in POSITIONED:
        css.insert(0, f"{sel} {{ position: relative; isolation: isolate; }}")
    for k, m in enumerate(section.models[:24]):
        w, h = max(1, int(m.get("w") or 1)), max(1, int(m.get("h") or 1))
        x, y = int(m.get("x") or 0), int(m.get("y") or 0)
        colour = _colour(m)
        jsx = scene_jsx(m, k) if m.get("mode") == "scene" else frame_jsx(m, k)
        (back if m.get("behind") else front).append(jsx)
        if m.get("mode") != "scene":
            css.append(f"{sel} .m3d-{k} {{ border: 2px dashed color-mix(in oklch, {colour} 55%, #808080); "
                       f"background: linear-gradient(135deg, color-mix(in oklch, {colour} 24%, transparent), "
                       f"color-mix(in oklch, {colour} 8%, transparent)); }}")
        place = (f"position: {'fixed' if m.get('fixed') else 'absolute'}; left: {x / frame.width() * 100:.3f}%; top: {y}px; "
                 f"width: {w / frame.width() * 100:.3f}%; height: {h}px; margin: 0; z-index: {-1 if m.get('behind') else 1};")
        css.append(f"@media (min-width: 1200px) {{ {sel} .m3d-{k} {{ {place} }} }}")
        if m.get("behind"):
            css.append(f"@media (max-width: 1199px) {{ {sel} .m3d-{k} {{ position: absolute; inset: 0; width: auto; height: auto; "
                       "z-index: -1; opacity: 0.5; } }")
        else:
            css.append(f"@media (max-width: 1199px) {{ {sel} .m3d-{k} {{ position: relative; width: 100%; max-width: {w}px; "
                       f"aspect-ratio: {w} / {h}; margin: 24px auto 0; }} }}")
    css.append(f"@media (prefers-reduced-motion: reduce) {{ {sel} video.m3d {{ animation: none; }} }}")
    pack = lambda xs: ("\n" + "\n".join(xs) + "\n") if xs else ""  # noqa: E731
    return pack(back), pack(front), "\n".join(css) + "\n"


_ROOT = r'(<(section|header|footer|div|nav|aside)\b[^>]*\bdata-swarm-section="{sid}"[^>]*>)'


def inject(code: str, section: Section) -> str:
    """The section component with its canvases / 3D scenes put into its root element (and the imports they need)."""
    if not section.models:
        return code
    sel = f'[data-swarm-section="{section.id}"]'
    back, front, css = layers(section, sel)
    m = re.search(_ROOT.format(sid=re.escape(section.id)), code)
    if m is None:
        return code
    tag = m.group(2)
    end = code.rfind(f"</{tag}>")
    if end < m.end():
        return code
    style = f"\n<style>{{{json.dumps(css)}}}</style>\n"
    code = code[:m.end()] + back + code[m.end():end] + front + style + code[end:]
    imports = ""
    if "<ThreeScene" in code:
        imports += 'import { ThreeScene } from "@/components/ThreeScene";\n'
    if "<SplineScene" in code:
        imports += 'import { SplineScene } from "@/components/SplineScene";\n'
    if imports:
        head = re.match(r'\s*"use client";[ \t]*\n', code)
        at = head.end() if head else 0
        code = code[:at] + imports + code[at:]
    return code


# ------------------------------------------------------------------ the user's own page: scenes rebuilt

def scenes_needed(sections: list[Section]) -> set[str]:
    kinds = {str((m.get("scene") or {}).get("kind") or "") for s in sections for m in s.models if m.get("mode") == "scene"}
    return kinds - {""}


def dependencies(kinds: set[str]) -> tuple[dict[str, str], dict[str, str]]:
    """(dependencies, devDependencies) the rebuilt scenes need — nothing when the page has none."""
    deps: dict[str, str] = {}
    dev: dict[str, str] = {}
    if "three" in kinds:
        deps["three"] = THREE_VERSION
        dev["@types/three"] = THREE_VERSION
    if "spline" in kinds:
        deps.update(SPLINE_VERSIONS)
    return deps, dev


THREE_SCENE = r'''"use client";

// Rebuilt from the scene captured on your own page (Chroma Clone): the scene, its camera and renderer settings,
// the motion observed on the page (replayed in a loop) and its response to the pointer.
import { useEffect, useRef } from "react";
import * as THREE from "three";

type Track = { uuid: string; property: "position" | "quaternion" | "scale"; times: number[]; values: number[] };
type Pointer = { uuid: string; property: "position" | "rotation"; dx: number[]; dy: number[] };
type Motion = { duration: number; tracks: Track[]; pointer: Pointer[] };
type Settings = {
  toneMapping?: number; toneMappingExposure?: number; outputColorSpace?: string;
  pixelRatio?: number; referenceWidth?: number; referenceHeight?: number;
  clearColor?: [number, number, number] | null; clearAlpha?: number; shadows?: boolean; shadowType?: number;
};

const get = async (url: string) => {
  const r = await fetch(url);
  return r.ok ? r.json() : null;
};

const qa = new THREE.Quaternion(), qb = new THREE.Quaternion();
function sample(t: Track, time: number, out: number[]) {
  const n = t.times.length, size = t.property === "quaternion" ? 4 : 3;
  if (!n) return false;
  let i = 0;
  while (i < n - 1 && t.times[i + 1] <= time) i++;
  const j = Math.min(i + 1, n - 1);
  const span = t.times[j] - t.times[i];
  const f = span > 0 ? Math.min(1, Math.max(0, (time - t.times[i]) / span)) : 0;
  if (t.property === "quaternion") {
    qa.fromArray(t.values, i * 4).normalize(); qb.fromArray(t.values, j * 4).normalize();
    qa.slerp(qb, f).toArray(out); return true;
  }
  for (let k = 0; k < size; k++) out[k] = t.values[i * size + k] + (t.values[j * size + k] - t.values[i * size + k]) * f;
  return true;
}

export function ThreeScene({ src, className, label, behind }: { src: string; className?: string; label: string; behind?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    let raf = 0, alive = true;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    const loader = new THREE.ObjectLoader();
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const target = { x: 0, y: 0 }, eased = { x: 0, y: 0 };
    const onPointer = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      target.x = Math.max(-1, Math.min(1, ((e.clientX - r.left) / Math.max(r.width, 1)) * 2 - 1));
      target.y = Math.max(-1, Math.min(1, ((e.clientY - r.top) / Math.max(r.height, 1)) * 2 - 1));
    };
    let cleanup = () => {};
    (async () => {
      const [sceneJson, cameraJson, motionJson, settings] = await Promise.all(
        ["scene", "camera", "motion", "renderer"].map((n) => get(`${src}/${n}.json`)));
      if (!alive || !sceneJson) return;
      const scene = (await loader.parseAsync(sceneJson)) as THREE.Object3D;
      let camera = (cameraJson && scene.getObjectByProperty("uuid", cameraJson.object?.uuid)) as THREE.Camera | undefined;
      if (!camera && cameraJson) camera = (await loader.parseAsync(cameraJson)) as THREE.Camera;
      if (!camera) camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
      const s = (settings || {}) as Settings;
      if (s.toneMapping !== undefined) renderer.toneMapping = s.toneMapping as THREE.ToneMapping;
      if (s.toneMappingExposure !== undefined) renderer.toneMappingExposure = s.toneMappingExposure;
      if (s.outputColorSpace) renderer.outputColorSpace = s.outputColorSpace as THREE.ColorSpace;
      // Read off the page in the renderer's working (linear) colour space: set back the same way.
      if (s.clearColor) renderer.setClearColor(new THREE.Color().setRGB(s.clearColor[0], s.clearColor[1], s.clearColor[2]), s.clearAlpha ?? 1);
      renderer.shadowMap.enabled = !!s.shadows;
      if (s.shadowType !== undefined) renderer.shadowMap.type = s.shadowType as THREE.ShadowMapType;
      el.appendChild(renderer.domElement);
      const motion = (motionJson || { duration: 0, tracks: [], pointer: [] }) as Motion;
      const find = (uuid: string) => (uuid === camera!.uuid ? camera! : scene.getObjectByProperty("uuid", uuid));
      const tracks = motion.tracks.map((t) => ({ t, o: find(t.uuid) })).filter((x) => x.o);
      const pointer = motion.pointer.map((p) => ({ p, o: find(p.uuid) })).filter((x) => x.o);
      const base = new Map(pointer.map(({ p, o }) => [p.uuid + p.property,
        p.property === "position" ? o!.position.toArray() : [o!.rotation.x, o!.rotation.y, o!.rotation.z]]));
      const size = () => {
        const w = Math.max(1, el.clientWidth), h = Math.max(1, el.clientHeight);
        renderer.setPixelRatio(s.pixelRatio ?? window.devicePixelRatio ?? 1);
        renderer.setSize(w, h, false);
        // Preserve the reference camera frustum/aspect/zoom. Reframing to fill a wrapper changes
        // the visible object's size. Responsive variants require their own reference measurements.
      };
      size();
      const resize = new ResizeObserver(size);
      resize.observe(el);
      window.addEventListener("pointermove", onPointer, { passive: true });
      const v = [0, 0, 0, 0], start = performance.now();
      const frame = (now: number) => {
        const time = motion.duration > 0 && !still ? ((now - start) / 1000) % motion.duration : 0;
        for (const { t, o } of tracks) {
          if (!sample(t, time, v)) continue;
          if (t.property === "quaternion") o!.quaternion.set(v[0], v[1], v[2], v[3]);
          else o![t.property].set(v[0], v[1], v[2]);
        }
        eased.x += (target.x - eased.x) * 0.08;
        eased.y += (target.y - eased.y) * 0.08;
        for (const { p, o } of pointer) {
          const b = base.get(p.uuid + p.property)!;
          const moved = [0, 1, 2].map((k) => b[k] + p.dx[k] * eased.x + p.dy[k] * eased.y);
          if (p.property === "position") o!.position.set(moved[0], moved[1], moved[2]);
          else o!.rotation.set(moved[0], moved[1], moved[2]);
        }
        renderer.render(scene as THREE.Scene, camera!);
        if (!still) raf = requestAnimationFrame(frame);
      };
      raf = requestAnimationFrame(frame);
      cleanup = () => {
        resize.disconnect();
        scene.traverse((o) => {
          const mesh = o as THREE.Mesh;
          mesh.geometry?.dispose?.();
          const mats = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : [];
          mats.forEach((m) => m.dispose());
        });
      };
    })().catch(() => { /* the frame stays empty rather than breaking the page */ });
    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      window.removeEventListener("pointermove", onPointer);
      cleanup();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [src]);
  return <div ref={box} className={className} role={behind ? undefined : "img"} aria-label={behind ? undefined : label}
    aria-hidden={behind ? true : undefined} />;
}
'''

SPLINE_SCENE = '''"use client";

// Captured frontend Spline scene loaded from the saved scene file (Chroma Clone).
import Spline from "@splinetool/react-spline";

export function SplineScene({ scene, className, label }: { scene: string; className?: string; label: string }) {
  return (
    <div className={className} role="img" aria-label={label}>
      <Spline scene={scene} />
    </div>
  );
}
'''


def component_files(kinds: set[str]) -> list[WorkspaceFile]:
    out = []
    if "three" in kinds:
        out.append(WorkspaceFile(path="components/ThreeScene.tsx", content=THREE_SCENE))
    if "spline" in kinds:
        out.append(WorkspaceFile(path="components/SplineScene.tsx", content=SPLINE_SCENE))
    return out
