"""Clone B2 · effect check: drive the reference page with Playwright and find out how it moves.

A step of its own, after the structure is read. The page is opened again (when CHROMASWARM_HEADED is not 0:
in a new tab of the user's browser, else a window of Chroma's own — playwright_engine/user_browser.py — with
the Motion Inspector cursor) and operated like a person would:

1. before anything scrolls, every below-the-fold element that starts hidden / offset / clipped is noted;
2. parallax: the page is scrolled 400px and elements drifting against it are measured (ratio);
3. a slow scroll, one viewport at a time: each element that starts revealing is timed frame by frame
   (start delay, duration until it is fully shown, starting offset and opacity, easing) — siblings
   that start one after the other give the stagger delay;
4. marquees (infinite sideways animations: cycle length), sticky / blurred header, smooth scroll,
   animation libraries, custom cursors and WebGL canvases;
5. up to 16 cards, rows, links and buttons are hovered for real: lift (px), scale, image zoom,
   preview images, underlines, with their transition duration and easing;
6. every control: where a link goes (same page / internal path and its role / external host / broken),
   and what a button without a link does when clicked for real in a fresh tab (navigates, opens a tab,
   a dialog, expands, changes content, scrolls). Nothing is typed, no form is submitted. These clicks run in
   a hidden browser of Chroma's own, never in the user's: nothing acts on an account they are signed in to;
7. what plays by itself right after load (intro animations, decorative loops), and marquees that run
   up / down as well as sideways.

Result: does the page move at all, what moves where (per section), how (a sentence per effect), and
the measured parameters the Motion MCP server builds the CSS with.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import statistics
from collections import Counter, defaultdict

from chromaswarm.clone.browser import launch_chromium
from playwright.async_api import async_playwright

from pydantic import BaseModel

from chromaswarm import frame
from chromaswarm.clone import motion
from chromaswarm.playwright_engine import user_browser as tabs
from chromaswarm.playwright_engine.swarm import Agent, SwarmOverlay
from chromaswarm.playwright_engine.inspection_navigation import REVEAL, VISIBLE_RECT
from chromaswarm.qa.reference_inspector import CONTEXT_HOOK

EFFECT_LABEL = {
    "scroll-reveal": "Hiện dần khi cuộn", "stagger-cards": "Hiện lần lượt từng thẻ", "parallax": "Parallax",
    "marquee": "Dải chạy ngang", "marquee-vertical": "Cột chạy dọc", "load-in": "Hiệu ứng khi tải trang",
    "loop": "Chuyển động lặp trang trí", "hover-lift": "Nổi lên khi rê chuột", "hover-zoom": "Phóng ảnh khi rê chuột",
    "hover-image": "Ảnh xem trước khi rê chuột", "underline-link": "Gạch chân link khi rê chuột",
    "sticky-blur": "Header dính, nền mờ", "smooth-scroll": "Cuộn mượt",
}


class MotionItem(BaseModel):
    effect: str
    section: str  # section id, "page" for page-wide
    label: str
    how: str  # how it works, in the user's words
    params: dict = {}


class Model3D(BaseModel):
    """A canvas on the reference (3D scene, WebGL animation), measured so the rebuild draws it at exactly its
    place and size: a labelled frame (someone else's page) or the captured scene itself (the user's own page,
    clone/scene3d.py)."""
    section: str
    top: int
    left: int
    w: int
    h: int
    webgl: bool
    animating: bool  # frames change on their own
    motion: float  # share of pixels changing per 0.4s (0-1)
    pointer: bool  # reacts to the mouse moving over it
    colour: str  # dominant colour (hex)
    dark: bool
    how: str
    id: str = ""  # "<section>-3d-<n>", stable across the build
    x: int = 0  # place inside its section (px, the section's own top-left)
    y: int = 0
    behind: bool = False  # under the section's words / covering it: a background, drawn behind the content
    fixed: bool = False  # position: fixed on the reference (stays put while the page scrolls)
    decorative: bool = False  # aria-hidden on the reference
    observed: bool = True  # motion / pointer measured (the first canvases only; the rest are framed, not watched)
    selector: str = ""
    rendering: str = "unknown"  # actual context type, not a visual guess that WebGL must be 3D


class MotionReport(BaseModel):
    experience: dict = {}  # document/experience checked before and after this pass
    browser_note: str = ""  # why the check ran in Chroma's own window instead of a tab of the user's browser
    has_motion: bool
    items: list[MotionItem] = []
    libs: list[str] = []
    unsupported: list[str] = []
    steps: int = 0  # viewports scrolled
    hovered: int = 0  # elements hovered for real
    per_section: dict[str, list[str]] = {}  # section id -> effect ids
    models: list[Model3D] = []  # canvases (3D / WebGL scenes) per section
    controls: list[dict] = []  # every button / link hovered: section, kind, size, what changes on hover
    params: dict[str, dict[str, dict]] = {}  # section id -> effect id -> measured parameters
    intro: list[dict] = []  # animations played once right after load (box, keyframes from/to, duration, easing)
    loops: list[dict] = []  # endless decorative animations that are not marquees (float, pulse, orbit…)
    targets: list[dict] = []  # stable element selectors, section and actual inspection outcome


def _med(values: list[float], default: float = 0) -> float:
    values = [v for v in values if v]
    return statistics.median(values) if values else default


def _ease(values: list[str]) -> str:
    ok = [v for v in values if v and (v.startswith("cubic-bezier(") or v in ("ease", "ease-in", "ease-out", "ease-in-out", "linear"))]
    return Counter(ok).most_common(1)[0][0] if ok else ""


def _inside(item: dict, box: dict) -> bool:
    mid = item["top"] + item.get("h", 0) / 2
    return box["top"] <= mid <= box["top"] + max(box["height"], 1)


def build_report(boxes: dict[str, dict], timed: list[dict], post: dict, parallax: list[dict], steps: int,
                 header: str | None = "site-header") -> MotionReport:
    """Effects per section with their measured parameters, from the raw probe results."""
    per: dict[str, list[str]] = defaultdict(list)
    params: dict[str, dict[str, dict]] = defaultdict(dict)
    items: list[MotionItem] = []

    def add(sid: str, effect: str, how: str, prm: dict, build: bool = True) -> None:
        if not build:  # reported (effect card, CLONE_BRIEF.md), not sent to the Motion MCP: it cannot build it yet
            if not any(i.effect == effect and i.section == sid for i in items):
                items.append(MotionItem(effect=effect, section=sid, label=EFFECT_LABEL.get(effect, effect), how=how,
                                        params={k: v for k, v in prm.items() if v not in (None, "", 0)}))
            return
        if effect in per[sid]:
            return
        per[sid].append(effect)
        params[sid][effect] = {k: v for k, v in prm.items() if v not in (None, "", 0)}
        items.append(MotionItem(effect=effect, section=sid, label=EFFECT_LABEL.get(effect, effect), how=how, params=params[sid][effect]))

    revealed = post.get("revealed", [])
    for sid, box in boxes.items():
        here = [t for t in timed if _inside(t, box) and t.get("end") is not None]
        loose = [r for r in revealed if _inside(r, box)]
        if here or loose:
            groups: dict[int, list[dict]] = defaultdict(list)
            for t in here:
                groups[t["parent"]].append(t)
            big = max(groups.values(), key=len) if groups else []
            loose_groups = Counter(r["parent"] for r in loose)
            stagger = len(big) >= 3 or (loose_groups and max(loose_groups.values()) >= 3)
            dur = _med([(t["end"] - (t["start"] or 0)) for t in here]) or _med([t["cssMs"] for t in here], 600)
            dur = round(max(150, min(dur, 1500)) / 10) * 10
            dist = round(_med([abs(t["fromY"]) for t in here]))
            ease = _ease([t["ease"] for t in here])
            starts = sorted(t["start"] or 0 for t in big)
            gap = round(_med([b - a for a, b in zip(starts, starts[1:]) if b - a > 15])) if len(starts) >= 2 else 0
            effect = "stagger-cards" if stagger else "scroll-reveal"
            how = (f"{'Từng thẻ hiện lần lượt' if stagger else 'Khối hiện dần'} khi cuộn tới: mờ → rõ"
                   + (f", trượt lên {dist}px" if dist else "") + f" trong {dur}ms" + (f" ({ease})" if ease else "")
                   + (f", thẻ sau trễ {gap}ms" if stagger and gap else ""))
            add(sid, effect, how, {"duration_ms": dur, "distance_px": dist, "easing": ease, "stagger_ms": gap})
        drift = [p for p in parallax if _inside(p, box)]
        if drift:
            ratio = _med([abs(p.get("ratio", 0)) for p in drift], 0.1)
            add(sid, "parallax", f"Ảnh trôi lệch nhịp cuộn khoảng {round(ratio * 100)}% (chậm/nhanh hơn trang)",
                {"distance_px": round(min(80, max(12, ratio * 200)))})
        loops = [m for m in post.get("marquee", []) if _inside(m, box)]
        across = [m for m in loops if m.get("axis", "x") == "x"]
        down = [m for m in loops if m.get("axis") == "y"]
        if across:
            cycle = round(_med([m.get("cycle", 0) for m in across], 30))
            add(sid, "marquee", f"Dải chạy ngang liên tục, một vòng khoảng {cycle}s, dừng khi rê chuột",
                {"cycle_s": max(6, min(cycle, 120))})
        if down:
            cycle = round(_med([m.get("cycle", 0) for m in down], 30))
            both = any(m.get("reverse") for m in down) and any(not m.get("reverse") for m in down)
            how = (f"{len(down)} cột tự chạy dọc liên tục" + (", hai cột ngược chiều nhau" if both else "")
                   + f", một vòng {cycle}s, đều (linear); nội dung cột được nhân đôi để vòng lặp liền mạch"
                   + f" (mỗi cột ~{round(_med([m['w'] for m in down]))}×{round(_med([m['h'] for m in down]))}px)")
            add(sid, "marquee-vertical", how, {"cycle_s": max(6, min(cycle, 180))}, build=False)
        hov = [h for h in post.get("hover", []) if _inside(h, box)]
        for effect in dict.fromkeys(e for h in hov for e in h.get("effects", [])):
            hp = [h["params"] for h in hov if effect in h.get("effects", []) and h.get("params")]
            dur = round(_med([x["duration_ms"] for x in hp], 300))
            ease = _ease([x["easing"] for x in hp])
            if effect == "hover-lift":
                lift = round(_med([x["lift_px"] for x in hp]))
                scale = _med([x["scale"] for x in hp if x["scale"] != 1], 1)
                how = ("Rê chuột: " + (f"nổi lên {lift}px" if lift else "nổi lên") + (f", phóng {scale:g}×" if scale != 1 else "")
                       + f", đổ bóng sâu hơn, {dur}ms")
                add(sid, effect, how, {"duration_ms": dur, "easing": ease, "distance_px": lift, "scale": scale if scale != 1 else 0})
            elif effect == "hover-zoom":
                zoom = _med([x["zoom"] for x in hp if x["zoom"] != 1], 1.05)
                add(sid, effect, f"Rê chuột: ảnh trong thẻ phóng {zoom:g}× trong khung, {dur}ms",
                    {"duration_ms": dur, "easing": ease, "scale": zoom})
            elif effect == "hover-image":
                add(sid, effect, f"Rê chuột lên từng dòng: ảnh xem trước hiện ra, {dur}ms", {"duration_ms": dur, "easing": ease})
            elif effect == "underline-link":
                add(sid, effect, f"Rê chuột lên link: gạch chân chạy ra, {dur}ms", {"duration_ms": dur, "easing": ease})
    if header:
        if post.get("sticky"):
            blur = post.get("blurPx") or 0
            add(header, "sticky-blur", "Header dính đầu trang khi cuộn" + (f", nền mờ blur {blur}px" if blur else ""),
                {"blur_px": blur})
        if post.get("smooth"):
            add(header, "smooth-scroll", "Cuộn mượt" + (" (Lenis)" if "Lenis" in post.get("libs", []) else ""), {})
    return MotionReport(has_motion=bool(items), items=items, libs=post.get("libs", []), unsupported=post.get("unsupported", []),
                        steps=steps, hovered=len(post.get("hover", [])), per_section=dict(per), params=dict(params))


def _section_of(boxes: dict[str, dict], item: dict) -> str:
    return next((k for k, b in boxes.items() if _inside(item, b)), "page")


def describe_frames(a: dict) -> str:
    """'translateY(540px) · opacity 0 → translateY(0) · opacity 1' from keyframe summaries."""
    def short(v: str) -> str:
        return " · ".join(x.split(": ", 1)[1] if x.startswith(("transform", "opacity")) else x
                          for x in v.split("; ") if x) or "—"
    return f"{short(a.get('from', ''))} → {short(a.get('to', ''))}"


def add_intro(report: MotionReport, boxes: dict[str, dict], loaded: dict) -> None:
    """Report-only items (not built by the Motion MCP): what plays once on load, and decorative loops."""
    intro, loops = loaded.get("intro") or [], loaded.get("loops") or []
    report.intro, report.loops = intro, loops
    groups: dict[str, list[dict]] = defaultdict(list)
    for a in intro:
        groups[_section_of(boxes, a)].append(a)
    for sid, items in groups.items():
        names = list(dict.fromkeys(a["name"] for a in items if a["name"]))
        dur = round(_med([a["dur"] for a in items], 600))
        first = items[0]
        how = (f"{len(items)} phần tử tự chạy một lần khi trang vừa tải" + (f" ({', '.join(names[:4])})" if names else "")
               + f": {describe_frames(first)}, {dur}ms" + (f", trễ {first['delay']}ms" if first["delay"] else "")
               + f", {first['easing']}; phần tử đầu ~{first['w']}×{first['h']}px ở y={first['top']}")
        report.items.append(MotionItem(effect="load-in", section=sid, label=EFFECT_LABEL["load-in"], how=how,
                                       params={"duration_ms": dur, "count": len(items)}))
    for sid in dict.fromkeys(_section_of(boxes, a) for a in loops):
        here = [a for a in loops if _section_of(boxes, a) == sid]
        names = list(dict.fromkeys(a["name"] for a in here if a["name"]))
        how = (f"{len(here)} chuyển động lặp mãi" + (f" ({', '.join(names[:4])})" if names else "")
               + f": {describe_frames(here[0])}, một vòng {round(here[0]['dur'] / 1000, 1)}s")
        report.items.append(MotionItem(effect="loop", section=sid, label=EFFECT_LABEL["loop"], how=how,
                                       params={"cycle_s": round(here[0]["dur"] / 1000, 1), "count": len(here)}))
    report.has_motion = report.has_motion or bool(intro or loops)


CANVAS_JS = r"""() => {
  const words = [...document.querySelectorAll("h1, h2, h3, h4, h5, h6, p, a, button, li, span")]
    .filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
    .map(e => e.getBoundingClientRect()).filter(q => q.width > 0 && q.height > 0);
  const canvases=[];
  const scan=root=>{for(const e of root.querySelectorAll('*')){
    if(e.localName==='chromaswarm-overlay')continue;
    if(e.localName==='canvas')canvases.push(e);
    if(e.shadowRoot)scan(e.shadowRoot);
  }};
  scan(document);
  return canvases.map(c => {
    const r = c.getBoundingClientRect();
    // Never acquire a context just to identify it: that would change an uninitialised canvas.
    const rendering=window.__csCanvasContexts?.get(c) || 'unknown';
    const webgl=/webgl/.test(rendering);
    let fixed = false;
    for (let e = c; e && e !== document.body; e = e.parentElement) if (getComputedStyle(e).position === "fixed") { fixed = true; break; }
    // Words drawn over it: the canvas is the background of what is written there.
    const under = words.some(q => { const cx = q.left + q.width / 2, cy = q.top + q.height / 2;
      return cx > r.left && cx < r.right && cy > r.top && cy < r.bottom; });
    return { ...target(c), rendering, top: Math.round(r.top + scrollY), left: Math.round(r.left), w: Math.round(r.width), h: Math.round(r.height), webgl,
             fixed, under, decorative: !!c.closest("[aria-hidden=true]") };
  }).filter(c => c.w >= 150 && c.h >= 150);
}"""
CANVAS_JS = CANVAS_JS.replace("=> {", "=> { const target=" + motion.TARGET + ";", 1)
WATCHED = 6  # canvases watched for motion / pointer (each takes ~2s); every canvas is framed
FRAMED = 24

DIFF_JS = r"""async (shots) => {
  // Pixel difference between consecutive screenshots of one canvas + its dominant colour (in the browser).
  const load = src => new Promise(ok => { const i = new Image(); i.onload = () => ok(i); i.src = src; });
  const imgs = await Promise.all(shots.map(load));
  const W = 96, H = Math.max(1, Math.round(96 * imgs[0].height / imgs[0].width));
  const px = imgs.map(i => { const c = document.createElement("canvas"); c.width = W; c.height = H;
                             const g = c.getContext("2d"); g.drawImage(i, 0, 0, W, H); return g.getImageData(0, 0, W, H).data; });
  const changed = (a, b) => { let n = 0; for (let k = 0; k < a.length; k += 4)
    if (Math.abs(a[k] - b[k]) + Math.abs(a[k+1] - b[k+1]) + Math.abs(a[k+2] - b[k+2]) > 30) n++; return n / (a.length / 4); };
  const diffs = []; for (let k = 1; k < px.length; k++) diffs.push(changed(px[k - 1], px[k]));
  let r = 0, g = 0, b = 0; const d = px[0];
  for (let k = 0; k < d.length; k += 4) { r += d[k]; g += d[k+1]; b += d[k+2]; }
  const n = d.length / 4; r = Math.round(r / n); g = Math.round(g / n); b = Math.round(b / n);
  return { diffs, colour: "#" + [r, g, b].map(v => v.toString(16).padStart(2, "0")).join(""), lum: (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 };
}"""


async def probe_models(page, boxes: dict[str, dict], overlay=None) -> list[Model3D]:
    """Frame every large canvas at its place in its section; watch the first ones for a moment: does it move
    on its own, does it follow the mouse."""
    import base64
    out: list[Model3D] = []
    per_section: dict[str, int] = {}
    for n, c in enumerate((await page.evaluate(CANVAS_JS))[:FRAMED]):
        sid = next((k for k, b in boxes.items() if b["top"] <= c["top"] + c["h"] / 2 <= b["top"] + max(b["height"], 1)), "page")
        box = boxes.get(sid) or {"top": 0, "left": 0, "width": frame.width(), "height": c["h"]}
        k = per_section[sid] = per_section.get(sid, 0) + 1
        covers = c["w"] * c["h"] >= 0.8 * float(box.get("width") or frame.width()) * float(box.get("height") or 1)
        place = {"id": f"{sid}-3d-{k}", "x": round(c["left"] - float(box.get("left") or 0)), "y": round(c["top"] - float(box.get("top") or 0)),
                 "behind": bool(c.get("under") or covers), "fixed": bool(c.get("fixed")), "decorative": bool(c.get("decorative")),
                 "selector":c["selector"], "rendering":c["rendering"]}
        if n >= WATCHED:
            kind = "canvas WebGL (chưa xác minh 3D)" if c["webgl"] else "hình vẽ canvas"
            out.append(Model3D(section=sid, top=c["top"], left=c["left"], w=c["w"], h=c["h"], webgl=c["webgl"],
                               animating=False, motion=0.0, pointer=False, colour="#808080", dark=False, observed=False,
                               how=f"{kind.capitalize()} {c['w']}×{c['h']}px (chưa quan sát chuyển động).", **place))
            continue
        locator = page.locator(c["selector"])
        await locator.evaluate(REVEAL)
        await asyncio.sleep(0.5)
        visible = await locator.evaluate(VISIBLE_RECT)
        # page.screenshot's clip is relative to the current viewport, unlike document geometry.
        clip = visible
        if clip["width"] < 20 or clip["height"] < 20:
            continue
        if overlay:
            with contextlib.suppress(Exception):
                await overlay.move(Agent.INSPECTOR, c["selector"])
                await overlay.note(Agent.INSPECTOR, f"Quan sát canvas {c['w']}×{c['h']}px: chuyển động, phản ứng chuột")
        async def shot():
            return await page.screenshot(clip=clip, scale="css",
                                        style="chromaswarm-overlay{visibility:hidden!important}")
        shots = []
        for _ in range(3):
            shots.append("data:image/png;base64," + base64.b64encode(await shot()).decode())
            await asyncio.sleep(0.4)
        await page.mouse.move(visible["x"] + visible["width"] * 0.2, visible["y"] + visible["height"] * 0.5)
        await asyncio.sleep(0.2)
        a = await shot()
        await page.mouse.move(visible["x"] + visible["width"] * 0.8, visible["y"] + visible["height"] * 0.3, steps=8)
        await asyncio.sleep(0.4)
        b = await shot()
        await page.mouse.move(2, 2)
        idle = await page.evaluate(DIFF_JS, shots)
        moved = await page.evaluate(DIFF_JS, ["data:image/png;base64," + base64.b64encode(x).decode() for x in (a, b)])
        motion = max(idle["diffs"] or [0])
        animating = motion > 0.01
        pointer = moved["diffs"][0] > max(0.02, motion * 2.5)
        kind = "canvas WebGL (chưa xác minh 3D)" if c["webgl"] else "hình vẽ canvas"
        how = (f"{kind.capitalize()} {c['w']}×{c['h']}px, "
               + (f"tự chuyển động liên tục (~{round(motion * 100)}% điểm ảnh đổi mỗi 0,4s)" if animating else "đứng yên khi không tương tác")
               + (", phản ứng khi rê chuột" if pointer else ", không phản ứng khi rê chuột")
               + f", tông {'tối' if idle['lum'] < 0.35 else 'sáng'} (màu chủ đạo {idle['colour']})"
               + (", làm nền cho nội dung" if place["behind"] else "") + ".")
        out.append(Model3D(section=sid, top=c["top"], left=c["left"], w=c["w"], h=c["h"], webgl=c["webgl"],
                           animating=animating, motion=round(motion, 3), pointer=pointer, colour=idle["colour"],
                           dark=idle["lum"] < 0.35, how=how, **place))
    return out


async def visit_motion_targets(page, rows: list[tuple[str, dict]], boxes: dict, overlay=None) -> list[dict]:
    """Point at effect owners, not a section's approximate cached coordinates.

    Visit in page order and keep multiple detected effects on the same target together.
    Detached/occluded targets remain explicit failures rather than an arrow at a viewport edge.
    """
    targets = {}
    for kind, row in rows:
        if not (selector := row.get("selector")):
            continue
        item = targets.setdefault(selector, {**row, "effects": [], "status": "pending"})
        if kind not in item["effects"]:
            item["effects"].append(kind)
    ordered = sorted(targets.values(), key=lambda item: item.get("top", 0))
    for item in ordered:
        mid = item.get("top", 0)+item.get("h", 0)/2
        item["section"] = next((k for k,b in boxes.items() if b["top"]<=mid<=b["top"]+b["height"]), "page")
        try:
            locator = page.locator(item["selector"])
            await locator.evaluate(REVEAL)
            visible = await locator.evaluate(VISIBLE_RECT)
            if not visible["width"] or not visible["height"]:
                item["status"] = "occluded"
                continue
            if overlay:
                reached = await overlay.move(Agent.INSPECTOR, item["selector"])
                if not reached:
                    item["status"] = "occluded"
                    continue
                await overlay.note(Agent.INSPECTOR, f"{item['section']} · {item.get('name', '')} · {', '.join(item['effects'])}")
                await page.wait_for_timeout(160)
            item["status"] = "observed"
        except Exception as e:
            item["status"], item["error"] = "unavailable", str(e)[:160]
    return ordered


def _headed() -> bool:
    return os.environ.get("CHROMASWARM_HEADED", "1") != "0"


async def inspect_motion(url: str, boxes: dict[str, dict], headed: bool | None = None,
                         width: int | None = None, height: int | None = None,
                         experience: str | None = None) -> MotionReport:
    """Open the reference, operate it and measure every effect (module docstring)."""
    headed = _headed() if headed is None else headed
    width, height = width or frame.width(), height or frame.height()
    async with async_playwright() as pw:
        tab = await tabs.user_browser.open_tab() if headed else None
        note = tabs.user_browser.note() if headed and tabs.enabled() and tab is None else ""
        browser = clicker = None
        try:
            if tab:
                page = tab  # the user's tab, at its own size
            else:
                browser = await launch_chromium(pw,headless=not headed,
                                                   args=[f"--window-size={width},{height + 100}", "--window-position=0,0"] if headed else [])
                page = await browser.new_page(viewport={"width": width, "height": height})
            await page.add_init_script(CONTEXT_HOOK)
            from chromaswarm.clone.reference_page import open_reference
            ref = await open_reference(page, url, expected=experience, timeout=600)
            initial = dict(ref.state)
            loaded: dict = {}
            with contextlib.suppress(Exception):  # right away: an intro plays in the first second
                loaded = await page.evaluate(motion.LOAD_JS)
            with contextlib.suppress(Exception):
                await page.wait_for_load_state("networkidle", timeout=8_000)
            overlay = None
            if headed:
                with contextlib.suppress(Exception):
                    overlay = await SwarmOverlay.attach(page, speed=1.4)
                    await overlay.hud("Kiểm tra hiệu ứng · Playwright đang thao tác trang mẫu")

            async def say(text: str) -> None:
                if overlay:
                    with contextlib.suppress(Exception):
                        await overlay.note(Agent.INSPECTOR, text)

            parallax: list[dict] = []
            with contextlib.suppress(Exception):
                await page.evaluate(motion.PRE_JS)
                await say("Tìm phần tử ẩn chờ hiện khi cuộn")
                parallax = await page.evaluate(motion.PARALLAX_JS)
            total = await page.evaluate("() => document.documentElement.scrollHeight")
            timed: list[dict] = []
            steps = 0
            y = 0
            while y < total and steps < 40:
                steps += 1
                await say(f"Cuộn thử {steps} · đo thời gian hiện của từng khối")
                with contextlib.suppress(Exception):
                    timed += await page.evaluate(motion.STEP_JS, y)
                y += int(height * 0.7)
                total = await page.evaluate("() => document.documentElement.scrollHeight")
            await page.evaluate("() => scrollTo(0, document.documentElement.scrollHeight)")
            await asyncio.sleep(0.4)

            async def on_hover(sel: str, i: int, n: int, kind: str) -> None:
                if overlay:
                    await overlay.move(Agent.INSPECTOR, sel)
                    await say(f"Rê chuột thử {i + 1}/{n} · {kind}")

            targets = []
            async def on_effect(post):
                scenes = await page.evaluate(motion.SCENES_JS)
                rows = [(kind, row) for kind, group in (
                    ("intro", loaded.get("intro", [])), ("loop", loaded.get("loops", [])),
                    ("parallax", parallax), ("scroll-reveal", post.get("revealed", [])),
                    ("marquee", post.get("marquee", [])), ("scene",scenes)) for row in group]
                targets.extend(await visit_motion_targets(page, rows, boxes, overlay))

            post: dict = {}
            with contextlib.suppress(Exception):
                post = await motion.probe(page, on_hover=on_hover if overlay else None, on_effect=on_effect)
            models: list[Model3D] = []
            with contextlib.suppress(Exception):
                models = await probe_models(page, boxes, overlay)
            controls: list[dict] = []
            with contextlib.suppress(Exception):
                controls = await motion.sweep_controls(page, on_hover=on_hover if overlay else None)
            with contextlib.suppress(Exception):
                await say("Bấm thử từng nút: nút dẫn tới đâu, mở gì")
                clicker = await launch_chromium(pw) if headed else browser  # hidden, signed in to nothing
                controls = await motion.click_controls(clicker, url, controls, width=width, height=height)
            if overlay:
                with contextlib.suppress(Exception):
                    await overlay.hud(None)
            await ref.assert_same(initial)
        finally:
            if tab:
                await tabs.user_browser.close_tab(tab)
            if clicker and clicker is not browser:
                await clicker.close()
            if browser:
                await browser.close()
    report = build_report(boxes, timed, post, parallax, steps)
    report.experience = ref.report()
    report.browser_note = note
    add_intro(report, boxes, loaded)
    for m in models:
        report.items.append(MotionItem(effect="canvas-3d", section=m.section, label="Mô hình 3D / canvas", how=m.how,
                                       params={"w": m.w, "h": m.h}))
    report.models = models
    report.targets = targets + [{"selector":m.selector, "section":m.section, "effects":["canvas"],
                                "rendering":m.rendering, "status":"observed" if m.observed else "not_observed"}
                               for m in models]
    for ctl in controls:
        ctl["section"] = next((k for k, b in boxes.items() if b["top"] <= ctl["top"] + ctl["h"] / 2 <= b["top"] + max(b["height"], 1)), "page")
    report.controls = controls
    report.hovered = max(report.hovered, len(controls))
    report.has_motion = report.has_motion or any(m.animating for m in models)
    return report


def summary(report: MotionReport) -> str:
    """One line for the Studio notice."""
    note = f" {report.browser_note}" if report.browser_note else ""
    if not report.has_motion:
        return (f"Kiểm tra hiệu ứng: đã cuộn {report.steps} màn hình và rê chuột {report.hovered} phần tử — "
                "trang mẫu không có hiệu ứng hay animation nào đáng kể." + note)
    kinds = list(dict.fromkeys(i.label.lower() for i in report.items))
    out = (f"Kiểm tra hiệu ứng: đã cuộn {report.steps} màn hình và rê chuột {report.hovered} phần tử — "
           f"tìm thấy {len(report.items)} hiệu ứng ({', '.join(kinds)}), đã đo thời gian, độ trượt và easing để dựng lại.")
    if report.libs:
        out += f" Thư viện: {', '.join(report.libs)}."
    if report.unsupported:
        out += f" Không dựng lại được bằng CSS: {', '.join(report.unsupported)}."
    return out + note
