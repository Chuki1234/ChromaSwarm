"""Clone sketch step: draw the page from what Chroma *read*, and check it against what is really there.

B2 (after the effect check), as a pass of its own:

1. `draw()` turns the measured reading (section boxes + components) into a grey-box sketch, 1440px wide:
   text = one bar per line, headings darker, buttons = pills, links = short underlined bars, pictures =
   crossed boxes, cards = outlines, inputs = framed fields, each section on its own measured background.
2. Coverage: a full-page screenshot of the reference is split into 24px cells; a cell "has content" when
   its pixels vary (text, pictures, edges — flat colour and soft gradients do not). Content cells that no
   sketched piece covers are reading gaps (e.g. a column of cards that kept moving while it was measured).
3. Gaps are measured again with every animation paused (`REGION_JS`): the pieces found there are added to
   their section, the sketch is redrawn and the coverage computed again.
4. Separate source screenshots and sketches, section by section, go to `artifacts/sketch/` (B7).

B10 (before the colour pass): the rebuild's wireframe is measured the same way and drawn as a sketch;
reference sketch | rebuild sketch, screen by screen, plus how much of the reference's sketched area the
rebuild covers per section (`compare_sketches`).

Component metadata holds geometry and computed style, never source strings or media URLs.
"""

from __future__ import annotations

import base64
import html
import json
import re
from pathlib import Path

CELL = 24


def _vector(p: dict, ink: str) -> str:
    """Render measured geometry through an allowlist, never interpolate source SVG markup."""
    vector = p.get("vector") or {}
    vb = vector.get("viewBox", [])
    if len(vb) != 4 or not all(isinstance(v, (int, float)) for v in vb) or min(vb[2:]) <= 0:
        return ""
    shapes = []
    numeric = {"d", "points", "x", "y", "width", "height", "rx", "ry", "cx", "cy", "r", "x1", "y1", "x2", "y2", "stroke-width"}
    for s in vector.get("shapes", [])[:100]:
        if s.get("tag") not in {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}:
            continue
        attrs = []
        for k, v in s.get("attrs", {}).items():
            v = str(v)
            if k in numeric and len(v) < 16000 and re.fullmatch(r"[\d\s.,+eEMmLlHhVvCcSsQqTtAaZz-]+", v):
                attrs.append(f'{k}="{html.escape(v, quote=True)}"')
            elif k == "transform" and re.fullmatch(r"matrix\([\d\s.,+eE-]+\)", v):
                attrs.append(f'transform="{v}"')
            elif k in ("fill", "stroke") and v in ("none", "ink"):
                attrs.append(f'{k}="{ink if v == "ink" else "none"}"')
            elif k == "fill-rule" and v in ("nonzero", "evenodd"):
                attrs.append(f'fill-rule="{v}"')
        shapes.append(f'<{s["tag"]} {" ".join(attrs)}/>')
    return (f'<svg x="{p["ax"]}" y="{p["ay"]}" width="{p["w"]}" height="{p["h"]}" '
            f'viewBox="{" ".join(str(v) for v in vb)}" fill="{ink}">{"".join(shapes)}</svg>') if shapes else ""


# ------------------------------------------------------------------ drawing

def _lum(hex_: str | None) -> float:
    if not hex_ or not hex_.startswith("#") or len(hex_) < 7:
        return 1.0
    r, g, b = (int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def pieces_abs(boxes: dict[str, dict], comps: dict[str, list[dict]]) -> list[dict]:
    """Every piece in page coordinates, with its section's background (to pick sketch greys)."""
    out = []
    for sid, box in boxes.items():
        for c in comps.get(sid, []):
            if c.get("kind") not in ("heading", "text", "link", "button", "image", "input", "card"):
                continue
            out.append({**c, "sid": sid, "ax": box.get("left", 0) + c.get("x", 0), "ay": box.get("top", 0) + c.get("y", 0),
                        "dark": _lum(box.get("bg") or box.get("page")) < 0.4})
    return out


def draw(boxes: dict[str, dict], comps: dict[str, list[dict]], height: int, gaps: list[dict] | None = None,
         title: str = "") -> str:
    """The sketch as SVG (page coordinates, 1440 wide)."""
    h = max(int(height), 1)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{frame.width()}" height="{h}" viewBox="0 0 {frame.width()} {h}">',
           f'<rect width="{frame.width()}" height="{h}" fill="#ffffff"/>']
    for sid, box in sorted(boxes.items(), key=lambda kv: kv[1].get("top", 0)):
        bg = box.get("bg") or "#ffffff"
        if not (bg.startswith("#") and len(bg) in (7, 9)):
            bg = "#ffffff"
        out.append(f'<rect x="{box.get("left", 0)}" y="{box.get("top", 0)}" width="{box.get("width", frame.width())}" '
                   f'height="{box.get("height", 0)}" fill="{bg[:7]}"/>')
        out.append(f'<text x="8" y="{box.get("top", 0) + 16}" font-family="monospace" font-size="12" '
                   f'fill="{"#ffffff" if _lum(bg) < 0.4 else "#9ca3af"}" opacity="0.7">{html.escape(sid)}</text>')
    # Frames first, then media, then text/controls: a late-discovered card cannot paint over its words.
    def layer(p):
        if p["kind"] == "image" and p.get("w", 0) * p.get("h", 0) >= boxes[p["sid"]].get("width", frame.width()) * boxes[p["sid"]].get("height", 0) * 0.5:
            return 0
        return 1 if p["kind"] in ("card", "button", "input") else 2 if p["kind"] == "image" else 3
    for idx, p in enumerate(sorted(pieces_abs(boxes, comps), key=layer)):
        ink, soft, line = ("#e5e7eb", "#4b5563", "#9ca3af") if p["dark"] else ("#374151", "#d1d5db", "#6b7280")
        x, y, w, hh = p["ax"], p["ay"], max(p.get("w", 0), 1), max(p.get("h", 0), 1)
        k = p["kind"]
        clip = p.get("clip")
        if clip and (clip["w"] <= 0 or clip["h"] <= 0):
            continue
        if clip:
            out.append(f'<defs><clipPath id="clip-{idx}"><rect x="{x + clip["x"]}" y="{y + clip["y"]}" width="{clip["w"]}" height="{clip["h"]}"/></clipPath></defs><g clip-path="url(#clip-{idx})">')
        if k in ("heading", "text", "link"):
            if p.get("vector"):
                vector = _vector(p, ink)
                if vector:
                    out.append(vector)
                    if clip:
                        out.append('</g>')
                    continue
            fs = max(p.get("fs") or 16, 8)
            lh = fs * (p.get("lh") or 1.3)
            lines = p.get("lines") or []
            bar = max(3, fs * (0.6 if k == "heading" else 0.42))
            tw = p.get("tw") or w
            if not lines:  # legacy checkpoints have only a block box: preserve alignment without a fake last line
                count = min(max(1, round(hh / lh)), 160)
                offset = (w - tw) / 2 if p.get("align") == "center" else w - tw if p.get("align") in ("right", "end") else p.get("tx", 0)
                lines = [{"x": offset, "y": n * lh, "w": tw, "h": lh} for n in range(count)]
            for row in lines:
                bw = row["w"]
                by = y + row["y"] + (row["h"] - bar) / 2
                fill = ink if k == "heading" else line
                out.append(f'<rect x="{x + row["x"]:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bar:.0f}" rx="{bar / 2:.0f}" fill="{fill}"/>')
            if k == "link" and p.get("underline"):
                out.append(f'<rect x="{x}" y="{y + hh - 2}" width="{w}" height="1.5" fill="{line}"/>')
        elif k == "button":
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{hh}" rx="{min(p.get("radius", 8), hh / 2)}" fill="{soft}" stroke="{line}"/>')
            for row in p.get("lines") or [{"x": w * 0.25, "y": hh / 2 - 3, "w": w * 0.5, "h": 6}]:
                out.append(f'<rect x="{x + row["x"]:.1f}" y="{y + row["y"] + row["h"] / 2 - 3:.1f}" width="{row["w"]:.1f}" height="6" rx="3" fill="{line}"/>')
        elif k == "image":
            vector = _vector(p, ink)
            if vector:
                out.append(vector)
                if clip:
                    out.append('</g>')
                continue
            opacity = 0.08 if layer(p) == 0 else 0.6
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{hh}" rx="{p.get("radius", 0)}" fill="{soft}" fill-opacity="{opacity}" stroke="{line}"/>')
            if p.get("media") == "shape":
                pass  # the measured radius already draws the badge/round avatar outline
            elif p.get("media_role") in ("icon", "logo"):
                label = p["media_role"].upper()
                out.append(f'<text x="{x + w / 2}" y="{y + hh / 2}" dominant-baseline="middle" text-anchor="middle" font-family="sans-serif" font-size="{min(12, w / len(label))}" fill="{ink}">{label}</text>')
            elif layer(p) != 0:
                out.append(f'<path d="M{x} {y}L{x + w} {y + hh}M{x + w} {y}L{x} {y + hh}" stroke="{line}" stroke-width="1"/>')
        elif k == "card":
            shade = round(_lum(p.get("bg")) * 255)
            neutral = f'#{shade:02x}{shade:02x}{shade:02x}' if p.get("bg") else "none"
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{hh}" rx="{p.get("radius", 0)}" fill="{neutral}" stroke="{line}" stroke-width="{max(1, p.get("border", 0))}"/>')
        elif k == "input":
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{hh}" rx="{p.get("radius", 4)}" fill="none" stroke="{line}" stroke-width="2"/>')
        if clip:
            out.append('</g>')
    for sid, b in boxes.items():
        for n, layer in enumerate(b.get("sketch_overlays", [])):
            gid = f'fade-{html.escape(sid, quote=True)}-{n}'
            start, end = (1, 0) if layer.get("reverse") else (0, 1)
            axis = f'x1="{start}" x2="{end}" y1="0" y2="0"' if layer.get("horizontal") else f'x1="0" x2="0" y1="{start}" y2="{end}"'
            stops = []
            for s in layer.get("stops", []):
                r, g, blue, a = s["color"]
                if a == 0:
                    r, g, blue, _ = next((v["color"] for v in layer["stops"] if v["color"][3] > 0), [255, 255, 255, 1])
                grey = round(0.2126 * r + 0.7152 * g + 0.0722 * blue)
                stops.append(f'<stop offset="{s["offset"]}" stop-color="rgb({grey},{grey},{grey})" stop-opacity="{a}"/>')
            out.append(f'<defs><linearGradient id="{gid}" {axis}>{"".join(stops)}</linearGradient></defs>'
                       f'<rect x="{b.get("left", 0) + layer["x"]}" y="{b.get("top", 0) + layer["y"]}" width="{layer["w"]}" height="{layer["h"]}" fill="url(#{gid})"/>')
    for g in gaps or []:
        out.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="#ef4444" fill-opacity="0.12" '
                   f'stroke="#ef4444" stroke-width="3" stroke-dasharray="10 6"/>')
        out.append(f'<text x="{g["x"] + 8}" y="{g["y"] + 22}" font-family="sans-serif" font-size="16" font-weight="700" '
                   f'fill="#ef4444">{"đã đo lại" if g.get("filled") else "đọc thiếu"}</text>')
    if title:
        out.append(f'<text x="{frame.width() - 12}" y="20" text-anchor="end" font-family="sans-serif" font-size="14" fill="#ef4444">{html.escape(title)}</text>')
    out.append("</svg>")
    return "\n".join(out)


# ------------------------------------------------------------------ occupancy / coverage

def occupancy(pieces: list[dict], height: int, pad: int = 1, boxes: dict[str, dict] | None = None) -> set[tuple[int, int]]:
    """Grid cells (col, row) covered by sketched pieces (a cell of slack around each). A card frame and a
    picture filling half its section or more are backgrounds: they do not count as having read what is on them."""
    cells: set[tuple[int, int]] = set()
    rows, cols = height // CELL + 1, frame.width() // CELL + 1
    for p in pieces:
        if p["kind"] == "card":
            continue
        if p["kind"] == "image" and boxes and p.get("sid") in boxes:
            b = boxes[p["sid"]]
            if p.get("w", 0) * p.get("h", 0) >= 0.5 * max(1, b.get("width", frame.width()) * b.get("height", 0)):
                continue
        x0, y0 = int(p["ax"] // CELL) - pad, int(p["ay"] // CELL) - pad
        x1, y1 = int((p["ax"] + p.get("w", 0)) // CELL) + pad, int((p["ay"] + p.get("h", 0)) // CELL) + pad
        for r in range(max(0, y0), min(rows, y1 + 1)):
            for c in range(max(0, x0), min(cols, x1 + 1)):
                cells.add((c, r))
    return cells


def regions(cells: set[tuple[int, int]], min_cells: int = 8) -> list[dict]:
    """Connected uncovered cells → page rectangles (small specks dropped)."""
    seen: set[tuple[int, int]] = set()
    out = []
    for start in cells:
        if start in seen:
            continue
        stack, group = [start], []
        seen.add(start)
        while stack:
            c, r = stack.pop()
            group.append((c, r))
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                n = (c + d[0], r + d[1])
                if n in cells and n not in seen:
                    seen.add(n)
                    stack.append(n)
        if len(group) >= min_cells:
            xs, ys = [g[0] for g in group], [g[1] for g in group]
            out.append({"x": min(xs) * CELL, "y": min(ys) * CELL, "w": (max(xs) - min(xs) + 1) * CELL,
                        "h": (max(ys) - min(ys) + 1) * CELL, "cells": len(group)})
    return sorted(out, key=lambda g: -g["cells"])


def coverage(content: set[tuple[int, int]], covered: set[tuple[int, int]]) -> tuple[float, set[tuple[int, int]]]:
    if not content:
        return 100.0, set()
    missing = content - covered
    return round(100 * (1 - len(missing) / len(content)), 1), missing


CONTENT_JS = r"""async ({ src, cell, width }) => {
  // Cells of a full-page screenshot that hold something (text, pictures, edges): luminance varies inside.
  const img = await new Promise(ok => { const i = new Image(); i.onload = () => ok(i); i.src = src; });
  const scale = width / img.width, W = width, H = Math.round(img.height * scale);
  const c = document.createElement("canvas"); c.width = W; c.height = H;
  const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(img, 0, 0, W, H);
  const out = [];
  for (let y = 0; y < H; y += cell) {
    const d = g.getImageData(0, y, W, Math.min(cell, H - y)).data, rowW = W * 4, hh = Math.min(cell, H - y);
    for (let x = 0; x < W; x += cell) {
      let n = 0, s = 0, s2 = 0;
      for (let yy = 0; yy < hh; yy += 2) for (let xx = x; xx < Math.min(x + cell, W); xx += 2) {
        const k = yy * rowW + xx * 4, l = 0.2126 * d[k] + 0.7152 * d[k + 1] + 0.0722 * d[k + 2];
        n++; s += l; s2 += l * l;
      }
      const sd = Math.sqrt(Math.max(0, s2 / n - (s / n) ** 2));
      if (sd > 14) out.push([x / cell, y / cell]);
    }
  }
  return { cells: out, height: H };
}"""

# Gap recovery uses the same detailed extractor as the initial read; never resumes frozen animations.
from chromaswarm import frame
from chromaswarm.clone.components import COMPONENTS_JS

REGION_JS = r"""({ rects, limit }) => {
  const read = """ + COMPONENTS_JS + r""";
  const data = read({boxes:[{key:'page',left:0,top:0,width:innerWidth,height:document.documentElement.scrollHeight}],built:false,limit:2000});
  return (data.comps.page || []).filter(p => rects.some(R => {
    const ix=Math.max(0,Math.min(p.x+p.w,R.x+R.w)-Math.max(p.x,R.x));
    const iy=Math.max(0,Math.min(p.y+p.h,R.y+R.h)-Math.max(p.y,R.y));
    return ix*iy>=0.5*p.w*p.h;
  })).slice(0,limit).map(p => ({...p,ax:p.x,ay:p.y}));
}"""


def _iou(a: dict, b: dict) -> float:
    ix = max(0, min(a["ax"] + a["w"], b["ax"] + b["w"]) - max(a["ax"], b["ax"]))
    iy = max(0, min(a["ay"] + a["h"], b["ay"] + b["h"]) - max(a["ay"], b["ay"]))
    inter = ix * iy
    union = a["w"] * a["h"] + b["w"] * b["h"] - inter
    return inter / union if union else 0.0


def add_found(boxes: dict[str, dict], comps: dict[str, list[dict]], found: list[dict]) -> int:
    """Pieces measured again in the gaps → their section (section-relative), unless already there."""
    have = pieces_abs(boxes, comps)
    added = 0
    for f in found:
        cy = f["ay"] + f["h"] / 2
        sid = next((k for k, b in boxes.items() if b.get("top", 0) <= cy <= b.get("top", 0) + b.get("height", 0)), None)
        if not sid or any(_iou(f, h) > 0.4 for h in have):
            continue
        # A text inside a picture of the same gap is part of it (a screenshot's own words).
        if f["kind"] != "image" and any(g["kind"] == "image" and g is not f and _iou({**f, "w": f["w"], "h": f["h"]}, g) > 0
                                        and g["ax"] <= f["ax"] and g["ay"] <= f["ay"] and g["ax"] + g["w"] >= f["ax"] + f["w"]
                                        and g["ay"] + g["h"] >= f["ay"] + f["h"] for g in found):
            continue
        box = boxes[sid]
        piece = {k: v for k, v in f.items() if k not in ("ax", "ay")}
        if piece["kind"] in ("link", "button") and not piece.get("vision"):
            piece["kind"] = "text"  # found in a gap, its behaviour unknown: drawn as words, never a dead control
        piece.update(x=int(f["ax"] - box.get("left", 0)), y=int(f["ay"] - box.get("top", 0)), found=True)
        comps.setdefault(sid, []).append(piece)
        have.append({**f, "sid": sid})
        added += 1
    return added


# ------------------------------------------------------------------ vision: what is in a gap

VISION_KINDS = {"image", "card", "button", "text", "heading", "logo", "icon", "input", "video", "mixed"}
VISION_LAYOUTS = {"single", "row", "column", "grid"}
VISION_SYSTEM = """You look at a crop of a web page that a layout reader could not measure.
Name the user-interface components it shows, as JSON only:
{"kind": one of image|card|button|text|heading|logo|icon|input|video|mixed,
 "count": how many of them (1-24), "layout": single|row|column|grid, "rows": n, "cols": n,
 "note": a few words on what it is (e.g. "two columns of CV template previews")}.
Count repeated items (cards, logos, buttons) one by one. Never transcribe the page's words."""
# Their kind in the reading (what the rebuild draws): pictures of any kind are images, a mixed block a card.
AS_KIND = {"logo": "image", "icon": "image", "video": "image", "mixed": "card"}


def parse_vision(raw: dict) -> dict | None:
    """The model's answer, validated against closed sets (anything else = no answer)."""
    if not isinstance(raw, dict) or raw.get("kind") not in VISION_KINDS:
        return None
    layout = raw.get("layout") if raw.get("layout") in VISION_LAYOUTS else "single"
    try:
        count = max(1, min(int(raw.get("count") or 1), 24))
        rows = max(1, min(int(raw.get("rows") or 1), 12))
        cols = max(1, min(int(raw.get("cols") or 1), 12))
    except (TypeError, ValueError):
        return None
    if layout == "single":
        rows = cols = count = 1
    elif layout == "row":
        rows, cols = 1, count
    elif layout == "column":
        rows, cols = count, 1
    else:
        count = min(count, rows * cols) or rows * cols
    return {"kind": raw["kind"], "count": count, "layout": layout, "rows": rows, "cols": cols,
            "note": str(raw.get("note") or "")[:80]}


def pieces_from_vision(gap: dict, seen: dict, gutter: int = 16) -> list[dict]:
    """A described gap → pieces of that kind laid out on its grid (page coordinates)."""
    rows, cols = seen["rows"], seen["cols"]
    w = (gap["w"] - gutter * (cols - 1)) / cols
    h = (gap["h"] - gutter * (rows - 1)) / rows
    kind = AS_KIND.get(seen["kind"], seen["kind"])
    out = []
    for n in range(seen["count"]):
        r, c = divmod(n, cols)
        out.append({"kind": kind, "ax": round(gap["x"] + c * (w + gutter)), "ay": round(gap["y"] + r * (h + gutter)),
                    "w": max(8, round(w)), "h": max(8, round(h)), "fs": 16 if kind != "heading" else 32, "fw": 400,
                    "lh": 1.4, "color": "#000000", "radius": 8 if kind in ("card", "button", "image") else 0,
                    "chars": 24 if kind in ("text", "heading", "button") else 0,
                    "media": seen["kind"] if kind == "image" else "", "vision": seen["note"] or seen["kind"]})
    return out


def placeholder(gap: dict) -> list[dict]:
    """No vision model: keep the gap's place as one block, so the rebuild does not close it up."""
    return [{"kind": "image", "ax": gap["x"], "ay": gap["y"], "w": gap["w"], "h": gap["h"], "fs": 16, "fw": 400,
             "color": "#000000", "radius": 0, "media": "unknown", "vision": "chưa nhận dạng"}]


async def describe_gaps(page, gaps: list[dict], vision) -> list[tuple[dict, dict | None]]:
    """Crop each gap off the reference (animations paused) and ask the vision model what it is."""
    import asyncio
    out = []
    for g in gaps[:8]:
        seen = None
        if vision is not None:
            try:
                crop = await page.screenshot(type="jpeg", quality=75, full_page=True,
                                             clip={"x": g["x"], "y": g["y"], "width": g["w"], "height": g["h"]})
                raw = await asyncio.to_thread(vision.complete_json, VISION_SYSTEM,
                                              f"The crop is {g['w']}x{g['h']} px of a {frame.width()}px-wide page.",
                                              [_data_url(crop, "image/jpeg")], 400)
                seen = parse_vision(raw)
            except Exception:  # noqa: BLE001 — no answer = a placeholder block
                seen = None
        out.append((g, seen))
    return out


# ------------------------------------------------------------------ the B2 pass

def _data_url(data: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode()


async def _pairs(page, left_src: str, right_svg: str, height: int, out_dir: Path, prefix: str,
                 labels: tuple[str, str]) -> list[str]:
    """Left image | right sketch, one JPEG per 900px screen."""
    doc = (f'<html><body style="margin:0;background:#fff;width:{frame.width() * 2 + 24}px">'
           f'<div style="display:flex;gap:24px;align-items:flex-start">'
           f'<div style="position:relative;width:{frame.width()}px"><img src="{left_src}" style="display:block;width:{frame.width()}px"/>'
           f'<div style="position:absolute;top:8px;left:8px;background:#111;color:#fff;font:600 16px sans-serif;padding:4px 10px;border-radius:6px">{labels[0]}</div></div>'
           f'<div style="position:relative;width:{frame.width()}px">{right_svg}'
           f'<div style="position:absolute;top:8px;left:8px;background:#111;color:#fff;font:600 16px sans-serif;padding:4px 10px;border-radius:6px">{labels[1]}</div></div>'
           f'</div></body></html>')
    await page.set_viewport_size({"width": frame.width() * 2 + 24, "height": frame.height()})
    await page.set_content(doc, wait_until="load")
    names = []
    for k, y in enumerate(range(0, min(height, frame.height() * 14), frame.height())):
        name = f"{prefix}-{k + 1:02d}.jpg"
        await page.screenshot(path=str(out_dir / name), type="jpeg", quality=72, full_page=True,
                              clip={"x": 0, "y": y, "width": frame.width() * 2 + 24, "height": min(frame.height(), height - y)})
        names.append(name)
    return names


async def section_previews(page, shot: bytes, svg: str, boxes: dict[str, dict], height: int,
                           out_dir: Path) -> list[dict]:
    """Independent, full-width assets per measured section. Never cut a section at viewport boundaries."""
    crops = []
    for sid, b in boxes.items():
        top = max(0, int(b.get("top", 0)))
        h = min(int(b.get("height", 0)), height - top)
        if h > 0:
            crops.append({"id": sid, "top": top, "height": h, "width": frame.width()})
    images = await page.evaluate(r"""async ({source, sketch, crops, width}) => {
      const load = src => new Promise((resolve,reject) => {const i=new Image(); i.onload=()=>resolve(i); i.onerror=reject; i.src=src;});
      const [a,b]=await Promise.all([load(source),load(sketch)]);
      return crops.map(c => {
        const render = img => {
          const canvas=document.createElement('canvas'); canvas.width=width; canvas.height=c.height;
          const ctx=canvas.getContext('2d'); ctx.fillStyle='#fff'; ctx.fillRect(0,0,width,c.height);
          const scale=img.naturalWidth/width;
          ctx.drawImage(img,0,c.top*scale,img.naturalWidth,c.height*scale,0,0,width,c.height);
          return canvas.toDataURL('image/jpeg',0.88).split(',')[1];
        };
        return {source:render(a),sketch:render(b)};
      });
    }""", {"source": _data_url(shot, "image/jpeg"), "sketch": _data_url(svg.encode(), "image/svg+xml"), "crops": crops, "width": frame.width()})
    for i, (crop, imgs) in enumerate(zip(crops, images), 1):
        for key, prefix in (("source", "source"), ("sketch", "outline")):
            name = f"{prefix}-{i:02d}.jpg"
            (out_dir / name).write_bytes(base64.b64decode(imgs[key]))
            crop[key] = name
    return crops


async def trace_marks(page, shot: bytes, boxes: dict[str, dict], comps: dict[str, list[dict]]) -> None:
    """Raster logos and oversized display type need a silhouette, not an X or a page-wide pill.

    Derive neutral geometry from the already captured screenshot. No image URL or source text is stored.
    This is only for reference sketch marks; ordinary photos remain crossed boxes.
    """
    marks = [p for p in pieces_abs(boxes, comps) if not p.get("vector") and p.get("media") != "shape"
             and ((p["kind"] == "image" and p.get("media_role") in ("logo", "icon"))
                  or (p["kind"] in ("heading", "text") and p.get("fs", 0) >= 96))
             and 8 <= p.get("w", 0) <= frame.width() and 8 <= p.get("h", 0) <= frame.height()]
    vectors = await page.evaluate(r"""async ({src,marks,width}) => {
      const img=await new Promise(ok=>{const i=new Image();i.onload=()=>ok(i);i.src=src;});
      return marks.map(p=>{
        const scale=Math.min(1,1000/p.w),w=Math.max(1,Math.round(p.w*scale)),h=Math.max(1,Math.round(p.h*scale));
        const c=document.createElement('canvas');c.width=w;c.height=h;
        const ctx=c.getContext('2d',{willReadFrequently:true}),ratio=img.naturalWidth/width;
        ctx.drawImage(img,p.ax*ratio,p.ay*ratio,p.w*ratio,p.h*ratio,0,0,w,h);
        const pixels=ctx.getImageData(0,0,w,h).data,lum=[];
        for(let i=0;i<pixels.length;i+=4) lum.push(.2126*pixels[i]+.7152*pixels[i+1]+.0722*pixels[i+2]);
        const sorted=[...lum].sort((a,b)=>a-b),low=sorted[Math.floor(sorted.length*.01)],high=sorted[Math.floor(sorted.length*.99)];
        if(high-low<8)return null;
        const middle=(high+low)/2,dark=sorted[Math.floor(sorted.length/2)]>middle,paths=[];
        let path='';
        for(let y=0;y<h;y++)for(let x=0;x<w;){
          const ink=v=>dark?v<middle:v>middle;
          if(!ink(lum[y*w+x])){x++;continue;}
          const start=x;while(x<w && ink(lum[y*w+x]))x++;
          path+=`M${start} ${y}h${x-start}v1h${start-x}z`;
          if(path.length>12000){paths.push(path);path='';}
        }
        if(path)paths.push(path);
        return {viewBox:[0,0,w,h],shapes:paths.slice(0,100).map(d=>({tag:'path',attrs:{d,fill:'ink'}}))};
      });
    }""", {"src": _data_url(shot, "image/jpeg"), "marks": marks, "width": frame.width()}) if marks else []
    for mark, vector in zip(marks, vectors):
        if vector:
            target = next((c for c in comps[mark["sid"]] if c.get("i") == mark.get("i") and c.get("kind") == mark["kind"]
                           and c.get("x") == mark.get("x") and c.get("y") == mark.get("y")), None)
            if target is not None:
                target["vector"] = vector


async def check_reading(url: str, boxes: dict[str, dict], comps: dict[str, list[dict]], out_dir: Path,
                        vision=None, experience: str | None = None) -> dict:
    """Sketch what was read, find reading gaps against the real page, measure them again (B2); what is
    still not read is cropped and named by the vision model (`vision`: JSONChat), or kept as a block."""
    from chromaswarm.clone.browser import launch_chromium
    from playwright.async_api import async_playwright

    from chromaswarm.clone.components import measure_reference
    out_dir.mkdir(parents=True, exist_ok=True)
    comps = {k: [dict(c) for c in v] for k, v in comps.items()}
    async with async_playwright() as pw:
        browser = await launch_chromium(pw)
        try:
            page = await browser.new_page(viewport={"width": frame.width(), "height": frame.height()})
            from chromaswarm.clone.reference_page import open_reference
            ref = await open_reference(page, url, expected=experience, timeout=600)
            initial = dict(ref.state)
            total = await page.evaluate("document.documentElement.scrollHeight")
            for y in range(0, total, frame.height() // 2):  # lazy content in, then back to the top
                await page.evaluate(f"window.scrollTo({{top: {y}, behavior: 'instant'}})")
                await page.wait_for_timeout(120)
            await page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
            await page.wait_for_timeout(600)
            # Freeze motion before both measurement and capture, so card tracks cannot move between them.
            await page.add_style_tag(content="*{animation-play-state:paused!important}")
            await page.evaluate("() => document.getAnimations().forEach(a => a.pause())")
            measured = await measure_reference(page, [{"key": sid, **box} for sid, box in boxes.items()])
            for sid, items in measured["comps"].items():
                if not items:
                    continue
                # measure_reference may widen a box; keep the caller's coordinate system intact.
                origin = measured["boxes"][sid]
                if origin.get("sketch_overlays"):
                    boxes[sid] = {**boxes[sid], "sketch_overlays": [{**o, "x": o["x"] + origin["left"] - boxes[sid].get("left", 0)} for o in origin["sketch_overlays"]]}
                comps[sid] = [{**c, "x": round(c["x"] + origin["left"] - boxes[sid].get("left", 0)),
                               "y": round(c["y"] + origin["top"] - boxes[sid].get("top", 0))} for c in items]
            shot = await page.screenshot(full_page=True, type="jpeg", quality=70)
            (out_dir / "reference.jpg").write_bytes(shot)
            await ref.assert_same(initial)
            work = await browser.new_page()
            await trace_marks(work, shot, boxes, comps)
            found_px = await work.evaluate(CONTENT_JS, {"src": _data_url(shot, "image/jpeg"), "cell": CELL, "width": frame.width()})
            height = int(found_px["height"])
            content = {(c, r) for c, r in found_px["cells"]}
            before, missing = coverage(content, occupancy(pieces_abs(boxes, comps), height, boxes=boxes))
            gaps = regions(missing)
            added = 0
            if gaps:
                found = await page.evaluate(REGION_JS, {"rects": gaps[:12], "limit": 240})
                added = add_found(boxes, comps, found)
            after, missing = coverage(content, occupancy(pieces_abs(boxes, comps), height, boxes=boxes))
            left = regions(missing)
            # Still not read: what the eye sees there, named by the vision model and laid out on its grid.
            described = []
            for g, seen in await describe_gaps(page, [r for r in left if r["w"] >= 48 and r["h"] >= 48], vision):
                if not seen and g.get("cells", 0) < 24:
                    continue  # a small unnamed speck (a gradient edge, a rule): not worth a block
                found = pieces_from_vision(g, seen) if seen else placeholder(g)
                n = add_found(boxes, comps, found)
                added += n
                described.append({**{k: g[k] for k in ("x", "y", "w", "h")}, "seen": seen, "added": n})
            after, missing = coverage(content, occupancy(pieces_abs(boxes, comps), height, boxes=boxes))
            left = regions(missing)
            for g in gaps:
                g["filled"] = not any(_iou({"ax": g["x"], "ay": g["y"], "w": g["w"], "h": g["h"]},
                                           {"ax": r["x"], "ay": r["y"], "w": r["w"], "h": r["h"]}) > 0.3 for r in left)
            # Only substantive unresolved gaps belong on the final drawing; recovered regions and
            # one-cell section-edge differences must not obscure the components being reviewed.
            svg = draw(boxes, comps, height, gaps=[g for g in left if g["w"] >= 48 and g["h"] >= 48])
            (out_dir / "sketch.svg").write_text(svg, encoding="utf-8")
            previews = await section_previews(work, shot, svg, boxes, height, out_dir)
        finally:
            await browser.close()
    result = {"coverage_before": before, "coverage": after, "gaps": len(gaps), "remeasured": added, "described": described,
              "gaps_left": [{k: g[k] for k in ("x", "y", "w", "h")} for g in left[:12]],
              "section_previews": previews, "pairs": [], "height": height}
    (out_dir / "manifest.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return {**result, "components": comps, "boxes": boxes}


# ------------------------------------------------------------------ the B10 check

def compare_sketches(ref_boxes: dict[str, dict], ref_comps: dict[str, list[dict]],
                     built_boxes: dict[str, dict], built_comps: dict[str, list[dict]]) -> dict:
    """How much of each reference section's sketched area the rebuild's sketch covers, both laid out
    section by section from the top of each section (the rebuild's sections may be taller or shorter)."""
    out: dict[str, float] = {}
    for sid, box in ref_boxes.items():
        if sid not in built_boxes:
            continue
        ref_local = pieces_abs({sid: {**box, "top": 0, "left": 0}}, {sid: ref_comps.get(sid, [])})
        built_local = pieces_abs({sid: {**built_boxes[sid], "top": 0, "left": 0}}, {sid: built_comps.get(sid, [])})
        h = int(max(box.get("height", 0), built_boxes[sid].get("height", 0))) + CELL
        a, b = occupancy(ref_local, h, pad=0), occupancy(built_local, h, pad=1)
        if a:
            out[sid] = round(100 * len(a & b) / len(a), 1)
    total = round(sum(out.values()) / len(out), 1) if out else 0.0
    return {"score": total, "sections": out}


def compare_pixels(ref_cells: set[tuple[int, int]], built_cells: set[tuple[int, int]],
                   ref_boxes: dict[str, dict], built_boxes: dict[str, dict]) -> dict:
    """What the eye sees, section by section: the reference screenshot's content cells that the rebuild's
    screenshot also has content in (one cell of slack), each section aligned at its own top. Missing regions
    come back in the rebuild's page coordinates (red frames on its screenshot)."""
    out: dict[str, float] = {}
    missing_px: list[dict] = []
    for sid, box in ref_boxes.items():
        bb = built_boxes.get(sid)
        if not bb:
            continue
        r0, r1 = int(box.get("top", 0) // CELL), int((box.get("top", 0) + box.get("height", 0)) // CELL)
        b0, b1 = int(bb.get("top", 0) // CELL), int((bb.get("top", 0) + bb.get("height", 0)) // CELL)
        ref_local = {(c, r - r0) for c, r in ref_cells if r0 <= r < r1}
        built_local = {(c, r - b0) for c, r in built_cells if b0 <= r < b1}
        slack = {(c + dc, r + dr) for c, r in built_local for dc in (-1, 0, 1) for dr in (-1, 0, 1)}
        if not ref_local:
            continue
        miss = ref_local - slack
        out[sid] = round(100 * (1 - len(miss) / len(ref_local)), 1)
        for g in regions(miss, min_cells=12)[:4]:
            missing_px.append({**g, "y": g["y"] + b0 * CELL, "sid": sid})
    total = round(sum(out.values()) / len(out), 1) if out else 0.0
    return {"score": total, "sections": out, "missing": missing_px}


def shot_with_frames(shot_src: str, width: int, height: int, frames: list[dict], title: str) -> str:
    """An SVG of a screenshot with red frames over what it lacks."""
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             f'<image href="{shot_src}" x="0" y="0" width="{width}" height="{height}"/>']
    for g in frames:
        parts.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="#ef4444" fill-opacity="0.1" '
                     f'stroke="#ef4444" stroke-width="3" stroke-dasharray="10 6"/>')
        parts.append(f'<text x="{g["x"] + 8}" y="{g["y"] + 22}" font-family="sans-serif" font-size="16" font-weight="700" fill="#ef4444">thiếu so với trang mẫu</text>')
    parts.append(f'<text x="{width - 12}" y="24" text-anchor="end" font-family="sans-serif" font-size="16" font-weight="700" fill="#ef4444">{html.escape(title)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


async def content_cells(page, shot: bytes) -> tuple[set[tuple[int, int]], int]:
    found = await page.evaluate(CONTENT_JS, {"src": _data_url(shot, "image/jpeg"), "cell": CELL, "width": frame.width()})
    return {(c, r) for c, r in found["cells"]}, int(found["height"])


async def shot_pairs(page, ref_shot: bytes, built_svg: str, height: int, out_dir: Path, prefix: str = "shot") -> list[str]:
    return await _pairs(page, _data_url(ref_shot, "image/jpeg"), built_svg, height, out_dir, prefix,
                        ("Trang mẫu (ảnh chụp)", "Bản dựng wireframe (ảnh chụp) · khung đỏ = thiếu"))


async def sketch_pairs_built(page, ref_svg: str, built_svg: str, height: int, out_dir: Path, prefix: str = "built") -> list[str]:
    return await _pairs(page, _data_url(ref_svg.encode(), "image/svg+xml"), built_svg, height, out_dir, prefix,
                        ("Sketch trang mẫu", "Sketch bản dựng (wireframe)"))
