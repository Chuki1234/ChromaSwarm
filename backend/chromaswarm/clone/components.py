"""Clone mode: the smallest pieces of a page — headings, text, links, buttons, images, inputs, cards.

The same JS reads both pages:

* the reference, per reader block (absolute page boxes), while it is analysed (B2), and again live
  during the 1:1 acceptance (B11);
* the rebuild, per `[data-swarm-section]` (each component gets `data-cs-comp="<section>:<i>"`, so the
  factory cursors can fly to it).

Only geometry and computed style are returned — never text, never image URLs — so a structure clone
of someone else's site carries nothing of its content.

`match()` pairs reference and rebuilt components of one section (same kind, nearest position);
`section_score()` turns the pairs into a 0–100 1:1 score; `tune_rules()` writes the CSS that brings the
rebuilt components' measurable style to the reference's (font size / weight / tracking / leading /
case, corner radius, button padding, card shadow and border) — desktop only, so phone layouts keep the
design system's own scale and QA's mobile checks.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict

from pydantic import BaseModel


COMPONENTS_JS = r"""(args) => {
  const { boxes, built, limit } = args;            // boxes: [{key, top, left, width, height}] (page px)
  // Endless animations (marquees, moving columns) are read at their first frame, then let run again: every
  // reading, of the reference and of the rebuild, finds their pieces in the same places.
  const held = document.getAnimations().filter(a => a.effect?.getComputedTiming().iterations === Infinity)
    .map(a => ({ a, at: a.currentTime, running: a.playState === "running" }));
  for (const { a } of held) { a.pause(); a.currentTime = 0; }
  const pixel = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = c => { pixel.clearRect(0,0,1,1); pixel.fillStyle = "#000"; pixel.fillStyle = c; pixel.fillRect(0,0,1,1);
                      const d = pixel.getImageData(0,0,1,1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  // Colours keep their transparency (#rrggbbaa) — a 62% grey text is not the same as solid black.
  const hex = c => "#" + c.slice(0, 3).map(v => v.toString(16).padStart(2, "0")).join("")
    + (c[3] < 0.98 ? Math.round(c[3] * 255).toString(16).padStart(2, "0") : "");
  const px = v => parseFloat(v) || 0;
  const sy = scrollY;
  const out = {};
  for (const b of boxes) out[b.key] = [];
  const rootOf = (el) => {
    if (built) { const s = el.closest("[data-swarm-section]"); return s ? s.getAttribute("data-swarm-section") : null; }
    // The block whose band holds the element's centre line: the one around it when there is one (the
    // smallest), else the nearest one sideways (a block can be narrower than its section's content).
    const r = el.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + sy + r.height / 2;
    let best = null, bestScore = Infinity;
    for (const b of boxes) {
      if (cy < b.top || cy > b.top + b.height) continue;
      const dx = cx < b.left ? b.left - cx : cx > b.left + b.width ? cx - b.left - b.width : 0;
      const score = dx * 1e7 + b.width * b.height;
      if (score < bestScore) { best = b.key; bestScore = score; }
    }
    return best;
  };
  const boxOf = {};
  if (built) for (const s of document.querySelectorAll("[data-swarm-section]")) {
    const r = s.getBoundingClientRect();
    boxOf[s.getAttribute("data-swarm-section")] = { top: r.top + sy, left: r.left, width: r.width, height: r.height };
  } else for (const b of boxes) boxOf[b.key] = b;
  const ownText = el => [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 0);
  // Measure glyph fragments, not the paragraph's block rectangle. Every wrapped line keeps its
  // own width and offset (including centred/right-aligned last lines); never return the words.
  const textLines = (el, r) => {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const fragments = [];
    for (let n; (n = walker.nextNode());) {
      if (!n.textContent.trim()) continue;
      const range = document.createRange(); range.selectNodeContents(n);
      for (const q of range.getClientRects()) if (q.width > 0.5 && q.height > 0.5)
        fragments.push({x:q.left-r.left, y:q.top-r.top, w:q.width, h:q.height});
    }
    const rows = [];
    for (const q of fragments.sort((a,b) => a.y-b.y || a.x-b.x)) {
      const row = rows.find(a => Math.abs((a.y+a.h/2)-(q.y+q.h/2)) < Math.min(a.h,q.h)*0.5);
      if (!row) rows.push({...q});
      else { const right=Math.max(row.x+row.w,q.x+q.w), bottom=Math.max(row.y+row.h,q.y+q.h);
        row.x=Math.min(row.x,q.x); row.y=Math.min(row.y,q.y); row.w=right-row.x; row.h=bottom-row.y; }
    }
    return rows.slice(0,160).map(q => Object.fromEntries(Object.entries(q).map(([k,v]) => [k,Math.round(v*10)/10])));
  };
  // Neutral vector geometry only: no SVG markup, scripts, text, URLs, or embedded images.
  const vectorOf = el => {
    if (el.tagName.toLowerCase() !== 'svg') return null;
    const vb=el.viewBox.baseVal, shapes=[];
    const attrs=['d','points','x','y','width','height','rx','ry','cx','cy','r','x1','y1','x2','y2'];
    const root=el.getCTM(); if (!root) return null;
    for (const s of el.querySelectorAll('path,rect,circle,ellipse,line,polyline,polygon')) {
      if (s.closest('defs,clipPath,mask,symbol')) continue;
      const cs=getComputedStyle(s); if(cs.display==='none' || cs.visibility==='hidden') continue;
      const a={};
      for(const k of attrs) { const v=s.getAttribute(k); if(v && v.length<16000 && /^[\d\s.,+eEa-zA-Z-]+$/.test(v)) a[k]=v; }
      const m=s.getCTM(); if(!m) continue;
      const t=root.inverse().multiply(m);
      a.transform=`matrix(${[t.a,t.b,t.c,t.d,t.e,t.f].join(' ')})`;
      a.fill=cs.fill==='none'?'none':'ink'; a.stroke=cs.stroke==='none'?'none':'ink';
      a['stroke-width']=String(px(cs.strokeWidth)||1); a['fill-rule']=cs.fillRule;
      shapes.push({tag:s.tagName.toLowerCase(),attrs:a}); if(shapes.length>=100) break;
    }
    return shapes.length ? {viewBox: vb.width ? [vb.x,vb.y,vb.width,vb.height] : [0,0,el.clientWidth,el.clientHeight], shapes} : null;
  };
  const opaque = c => c[3] > 0.05;
  const kindOf = (el, cs, r) => {
    const t = el.tagName;
    if (/^H[1-6]$/.test(t)) return ["heading", +t[1]];
    if (["IMG", "VIDEO", "CANVAS", "PICTURE", "svg", "SVG"].includes(t)) return ["image", 0];
    if (t === "INPUT" || t === "TEXTAREA" || t === "SELECT") return cs.type === "hidden" ? null : ["input", 0];
    const bg = rgba(cs.backgroundColor), bw = px(cs.borderTopWidth) + px(cs.borderBottomWidth);
    // A control drawn as plain text (no fill, no border) reads as a link, whatever its tag.
    if ((t === "BUTTON" || t === "A" || el.getAttribute("role") === "button") && (opaque(bg) || bw > 0) && (t === "BUTTON" || px(cs.paddingLeft) >= 6))
      return ["button", 0];
    if (t === "BUTTON" && (el.textContent || "").trim()) return ["link", 0];
    if (cs.backgroundImage.includes("url(") && r.width >= 120 && r.height >= 80 && !ownText(el)) return ["image", 0];
    const box = boxOf[rootOf(el)];
    const framed = opaque(bg) || bw > 0 || cs.boxShadow !== "none";
    if (framed && box && r.width >= 120 && r.height >= 36 && r.width < box.width * 0.9
        && (el.querySelector("img, picture, video, svg, h2, h3, h4, h5, h6, p, blockquote, button, [role=button]")
          || (el.textContent || "").trim().length >= 20)) return ["card", 0];
    if (ownText(el)) {
      if (px(cs.fontSize) >= 28) return ["heading", 0];
      return [t === "A" ? "link" : "text", 0];
    }
    return null;
  };
  const scope = built ? document.querySelectorAll("[data-swarm-section] *") : document.body.querySelectorAll("*");
  const taken = new Set();
  // Reference only: product mockups drawn in HTML (an app screen made of many tiny labels) are one picture,
  // not dozens of text pieces — the outermost frame that holds 8+ small texts and no large one.
  const mockups = new Set();
  if (!built) {
    const texts = [...document.body.querySelectorAll("*")].filter(e => ownText(e) && e.getBoundingClientRect().width > 0)
      .map(e => ({ e, fs: px(getComputedStyle(e).fontSize) }));
    const cands = [...document.body.querySelectorAll("div, figure, section, article, li")].filter(e => {
      const q = e.getBoundingClientRect();
      return q.width >= 200 && q.height >= 120 && q.width < innerWidth * 0.98;
    }).sort((a, b) => { const qa = a.getBoundingClientRect(), qb = b.getBoundingClientRect(); return qb.width * qb.height - qa.width * qa.height; });
    for (const c of cands) {
      if ([...mockups].some(m => m.contains(c))) continue;
      const inside = texts.filter(t => c.contains(t.e));
      const small = inside.filter(t => t.fs <= 14).length;
      // Mostly small labels / code lines (a window title may be a little larger), never a section heading.
      const longCopy = inside.filter(t => (t.e.textContent || '').trim().length > 100).length;
      if (small >= 8 && small >= 0.8 * inside.length && !inside.some(t => t.fs >= 20) && longCopy < 2) mockups.add(c);
    }
  }
  const glCanvas = built ? [] : [...document.querySelectorAll("canvas")].map(c => c.getBoundingClientRect()).filter(c => c.width > 80 && c.height > 40);
  const add = (el, cs, r, k, owner) => {
    const key = rootOf(owner || el);
    if (key === null || !(key in out) && !built) return false;
    if (built && !(key in out)) out[key] = [];
    if (out[key].length >= (limit || 60)) return false;
    if (k[0] !== "card" && k[0] !== "image") taken.add(el);
    const box = boxOf[key];
    const fg = rgba(cs.color), bg = rgba(cs.backgroundColor);
    let cx=r.left,cy=r.top,cr=r.right,cb=r.bottom;
    for(let p=el.parentElement;p && p!==document.body;p=p.parentElement){
      const s=getComputedStyle(p),q=p.getBoundingClientRect();
      if(s.overflowX!=='visible'){cx=Math.max(cx,q.left);cr=Math.min(cr,q.right);}
      if(s.overflowY!=='visible'){cy=Math.max(cy,q.top);cb=Math.min(cb,q.bottom);}
    }
    // Text pieces: how many characters they hold (a number, never the words) and the size of their biggest
    // glyphs (a link or button may carry its label in a larger inner span).
    let chars = 0, fsMax = px(cs.fontSize), tw = 0, tx = 0, lines = [];
    if (["heading", "text", "link", "button"].includes(k[0])) {
      chars = (el.textContent || "").replace(/\s+/g, " ").trim().length;
      // How wide the words really run (a block heading is often far wider than its lines).
      lines = textLines(el,r);
      if (lines.length) {
        tw = Math.round(Math.max(...lines.map(q => q.x+q.w)) - Math.min(...lines.map(q => q.x)));
        tx = Math.round(Math.min(...lines.map(q => q.x)));
      }
      for (const d of el.querySelectorAll("*")) {
        if ([...d.childNodes].some(x => x.nodeType === 3 && x.textContent.trim())) fsMax = Math.max(fsMax, px(getComputedStyle(d).fontSize));
      }
    }
    const comp = {
      kind: k[0], level: k[1],
      x: Math.round(r.left - box.left), y: Math.round(r.top + sy - box.top), w: Math.round(r.width), h: Math.round(r.height),
      fs: Math.round(fsMax * 10) / 10, fw: px(cs.fontWeight) || 400, chars, tw, tx, lines, align:cs.textAlign,
      lh: cs.lineHeight === "normal" ? 0 : Math.round(px(cs.lineHeight) / Math.max(px(cs.fontSize), 1) * 100) / 100,
      ls: Math.round(px(cs.letterSpacing) * 10) / 10, tt: cs.textTransform === "uppercase" ? "uppercase" : "",
      color: hex(fg), bg: opaque(bg) ? hex(bg) : null,
      radius: Math.round(Math.min(r.width/2,r.height/2,cs.borderTopLeftRadius.includes('%') ? Math.min(r.width,r.height)*px(cs.borderTopLeftRadius)/100 : px(cs.borderTopLeftRadius))),
      pad: [cs.paddingTop, cs.paddingRight, cs.paddingBottom, cs.paddingLeft].map(v => Math.round(px(v))),
      border: Math.round(px(cs.borderTopWidth)), shadow: cs.boxShadow !== "none",
      media: k[0] === "image" ? (mockups.has(el) ? "mockup" : el.tagName.toLowerCase()) : "",
      media_role: k[0] === 'image' ? (/logo|brand|wordmark/i.test([el.getAttribute('alt'),el.getAttribute('class'),el.getAttribute('aria-label'),el.getAttribute('src')].join(' '))
        || (el.closest('header,footer') && el.getAttribute('alt') && !mockups.has(el)) ? 'logo' : r.width <= 64 && r.height <= 64 ? 'icon' : 'image') : '',
      vector: k[0] === 'image' && r.width*r.height < box.width*box.height*0.5 ? vectorOf(el) : null,
      clip: {x:cx-r.left,y:cy-r.top,w:Math.max(0,cr-cx),h:Math.max(0,cb-cy)},
    };
    if (built) {
      const i = out[key].length;
      el.setAttribute("data-cs-comp", `${key}:${i}`);
      const cls = [...el.classList].filter(c => /^[a-z][a-z0-9-]*$/.test(c) && !c.startsWith("cs-")).slice(0, 2);
      const id = el.getAttribute("data-swarm-id");
      comp.sel = id ? `[data-swarm-id="${id}"]` : el.tagName.toLowerCase() + cls.map(c => "." + c).join("");
      comp.i = i;
    } else {
      el.setAttribute("data-cs-ref", `${key}:${out[key].length}`);
      comp.i = out[key].length;
    }
    out[key].push(comp);
    return true;
  };
  // Reference only: a heading / link / button whose words sit in separate pieces (two halves of a headline
  // either side of a picture; a huge email with a small caption) is measured piece by piece.
  const split = (el, cs, r, k) => {
    if (!["heading", "link", "button"].includes(k[0])) return false;
    const parts = [...el.querySelectorAll("*")].filter(d => [...d.childNodes].some(x => x.nodeType === 3 && x.textContent.trim()))
      .map(d => ({ d, r: d.getBoundingClientRect(), cs: getComputedStyle(d) })).filter(p => p.r.width >= 8 && p.r.height >= 8);
    if (parts.length < 2 || parts.length > 6) return false;
    const area = parts.reduce((a, p) => a + p.r.width * p.r.height, 0);
    const sizes = parts.map(p => px(p.cs.fontSize)), big = Math.max(...sizes);
    // Side by side with a real gap (two halves of a headline); lines stacked under each other are one piece.
    const apart = area < 0.5 * r.width * r.height && parts.some(a => parts.some(b => a !== b
      && Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top) > 0 && b.r.left - a.r.right > 40));
    const mixed = big >= 2 * Math.min(...sizes);
    if (!apart && !mixed) return false;
    taken.add(el);
    for (const p of parts) {
      const kind = px(p.cs.fontSize) >= 0.8 * big ? k : ["text", 0];
      add(p.d, p.cs, p.r, kind, el);
      taken.add(p.d);
    }
    return true;
  };
  let n = 0;
  for (const el of scope) {
    if (++n > 30000) break;
    // The rebuild's decorative copies (aria-hidden) are not components; on the reference, aria-hidden only
    // hides from screen readers — a huge decorative wordmark is still part of what people see.
    if (el.closest(built ? "chromaswarm-overlay, chromaswarm-handover, [aria-hidden=true]" : "chromaswarm-overlay, chromaswarm-handover")) continue;
    const cs = getComputedStyle(el);
    if (cs.display === "none") continue;
    const r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) continue;
    if (el.parentElement?.closest('svg') || (el.tagName === 'IMG' && el.parentElement?.tagName === 'PICTURE')) continue;
    // Big words hidden in the DOM and painted by a canvas over the same spot (WebGL type) are what people see.
    const gl = !built && px(cs.fontSize) >= 28 && ownText(el) && glCanvas.some(c => {
      const ix = Math.max(0, Math.min(r.right, c.right) - Math.max(r.left, c.left));
      const iy = Math.max(0, Math.min(r.bottom, c.bottom) - Math.max(r.top, c.top));
      return ix * iy >= 0.5 * r.width * r.height;
    });
    if (cs.visibility === "hidden" && !gl) continue;
    if (!built && !gl) {
      // The reference has been scrolled through, so what is still transparent is shown only on hover
      // (preview images, menus): not part of the resting layout. (The rebuild's scroll reveals may still be
      // transparent below the fold, so this is only done on the reference.)
      let o = 1;
      for (let e = el; e && e !== document.body && o >= 0.05; e = e.parentElement) {
        const ecs = getComputedStyle(e);
        if (ecs.display !== "contents") o *= parseFloat(ecs.opacity);  // a box-less wrapper's opacity paints nothing
      }
      if (o < 0.05) continue;
      // Slides parked outside a clipping frame (carousels, tab panels): not on screen, not in the layout.
      let shown = 1;
      for (let e = el.parentElement; e && e !== document.body && shown > 0.3; e = e.parentElement) {
        const ecs = getComputedStyle(e);
        if (ecs.overflowX === "visible" && ecs.overflowY === "visible") continue;
        const fr = e.getBoundingClientRect();
        const ix = Math.max(0, Math.min(r.right, fr.right) - Math.max(r.left, fr.left));
        const iy = Math.max(0, Math.min(r.bottom, fr.bottom) - Math.max(r.top, fr.top));
        shown = Math.min(shown, (ix * iy) / (r.width * r.height));
      }
      if (shown <= 0.01) continue;
    }
    // CSS-drawn icon backgrounds/badges/avatars have no img/SVG node of their own.
    const smallMark = ['DIV','SPAN','I'].includes(el.tagName) && r.width <= 64 && r.height <= 64
      && !el.textContent.trim() && (opaque(rgba(cs.backgroundColor)) || cs.backgroundImage!=='none' || px(cs.borderTopWidth)>0);
    if(smallMark){
      if(add(el,cs,r,['image',0])) { const c=out[rootOf(el)].at(-1);c.media_role='icon';c.media='shape'; }
      continue;
    }
    // Empty gradient layers fade the ends of clipped card tracks; keep their measured paint on top.
    if(!built && !el.textContent.trim() && !el.children.length && cs.position==='absolute' && px(cs.zIndex)>0
       && cs.backgroundImage.startsWith('linear-gradient(') && r.width>120 && r.height>16){
      const key=rootOf(el), b=boxOf[key];
      const stops=[...cs.backgroundImage.matchAll(/rgba?\([^)]*\)(?:\s+([\d.]+)%)?/g)].map(m=>({color:rgba(m[0].match(/rgba?\([^)]*\)/)[0]),offset:m[1]===undefined?null:+m[1]/100}));
      if(b && stops.length>=2){
        (b.sketch_overlays ??= []).push({x:r.left-b.left,y:r.top+sy-b.top,w:r.width,h:r.height,
          horizontal:/to (left|right)/.test(cs.backgroundImage),reverse:/to (top|left)/.test(cs.backgroundImage),
          stops:stops.map((s,i)=>({...s,offset:s.offset??i/(stops.length-1)}))});
      }
    }
    if (mockups.size && !mockups.has(el) && [...mockups].some(m => m.contains(el))) continue;
    const k = mockups.has(el) ? ["image", 0] : kindOf(el, cs, r);
    if (!k) continue;
    // aria-hidden affects assistive technology, not whether reference artwork/mockups are visible.
    // Text inside a heading / button / link already taken is part of it, not a component of its own.
    if (["text", "link", "heading"].includes(k[0])) {
      let p = el.parentElement, inside = false;
      while (p) { if (taken.has(p)) { inside = true; break; } p = p.parentElement; }
      if (inside) continue;
    }
    if (!built && split(el, cs, r, k)) continue;
    add(el, cs, r, k);
    if (k[0] === 'card' && ownText(el)) add(el, cs, r, ['text',0]);
  }
  if (!built) {
    // A section's box covers all of its pieces (widened sideways where they lie outside its block).
    for (const [key, list] of Object.entries(out)) {
      const b = boxOf[key];
      if (!b || !list.length) continue;
      const left = Math.min(b.left, ...list.map(c => b.left + c.x));
      const right = Math.max(b.left + b.width, ...list.map(c => b.left + c.x + c.w));
      if (left < b.left || right > b.left + b.width) {
        for (const c of list) c.x += Math.round(b.left - left);
        boxOf[key] = { ...b, left: Math.round(left), width: Math.round(right - left) };
      }
    }
  }
  for (const h of held) { h.a.currentTime = h.at; if (h.running) h.a.play(); }
  return { comps: out, boxes: boxOf };
}"""

BAND_JS = r"""(b) => {
  // Is this block painted the other way round from the page (a dark band on a light page, or the reverse)?
  const pixel = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = c => { pixel.clearRect(0,0,1,1); pixel.fillStyle = "#000"; pixel.fillStyle = c; pixel.fillRect(0,0,1,1);
                      return [...pixel.getImageData(0,0,1,1).data]; };
  const lum = ([r, g, bl]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
                               return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(bl); };
  const bgAt = (x, y) => {
    for (const el of document.elementsFromPoint(x, y)) {
      if (el.closest("chromaswarm-overlay")) continue;
      const q = el.getBoundingClientRect(), c = rgba(getComputedStyle(el).backgroundColor);
      if (c[3] > 200 && q.width >= b.width * 0.8) return c;
    }
    return null;
  };
  // Several points down the block's left edge (a rounded top corner or a thin rule must not decide it).
  const top = b.top - scrollY, bottom = Math.min(innerHeight - 4, top + b.height - 4);
  const samples = [0.15, 0.35, 0.55, 0.75].map(f => top + Math.max(24, (bottom - top) * f))
    .filter(y => y > 4 && y < innerHeight - 4).map(y => bgAt(Math.min(innerWidth - 4, b.left + 12), y)).filter(Boolean);
  let page = null;
  for (const el of [document.body, document.documentElement]) { const c = rgba(getComputedStyle(el).backgroundColor); if (c[3] > 200) { page = c; break; } }
  page = page || [255, 255, 255, 255];
  const flipped = samples.filter(c => Math.abs(lum(c) - lum(page)) > 0.45).length;
  // The block's own paint: the colour most samples agree on (the page's colour when it is transparent).
  const hex = c => "#" + c.slice(0, 3).map(v => v.toString(16).padStart(2, "0")).join("");
  const counts = {};
  for (const c of samples) counts[hex(c)] = (counts[hex(c)] || 0) + 1;
  const bg = Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0] || hex(page);
  return { band: samples.length > 0 && flipped > samples.length / 2, bg, page: hex(page) };
}"""


async def measure_reference(page, boxes: list[dict], limit: int = 260) -> dict:
    """Reference components, one block at a time with that block scrolled into view: pages that hide their
    text again once it leaves the screen (scroll-linked reveals) only show it while it is on screen."""
    import asyncio
    comps_out: dict[str, list[dict]] = {}
    boxes_out: dict[str, dict] = {}
    for b in boxes:
        await page.evaluate("(y) => scrollTo(0, y)", max(0, int(b["top"]) - 80))
        await asyncio.sleep(0.45)
        # Elements are assigned among all boxes (so a neighbour's pieces never leak in), kept for this one.
        found = await page.evaluate(COMPONENTS_JS, {"boxes": boxes, "built": False, "limit": limit})
        comps_out[b["key"]] = found["comps"].get(b["key"], [])
        paint = await page.evaluate(BAND_JS, b)
        boxes_out[b["key"]] = {**found["boxes"].get(b["key"], b), **paint}
    await page.evaluate("() => scrollTo(0, 0)")
    return {"comps": comps_out, "boxes": boxes_out}


KINDS = ("heading", "text", "link", "button", "image", "input", "card")
KIND_LABEL = {"heading": "Tiêu đề", "text": "Chữ", "link": "Link", "button": "Nút", "image": "Ảnh",
              "input": "Ô nhập", "card": "Thẻ"}
# Crews of the factory: one per kind group, each with its own colour.
CREWS = {"type": ("Tổ chữ", "#8B5CF6", ("heading", "text", "link")),
         "action": ("Tổ nút & ô nhập", "#3B82F6", ("button", "input")),
         "media": ("Tổ ảnh & thẻ", "#10B981", ("image", "card"))}
WEIGHTS = {"heading": 3.0, "button": 2.0, "card": 2.0, "image": 2.0, "input": 1.5, "text": 1.0, "link": 0.5}
DESKTOP = "@media (min-width: 1200px)"
# Kinds that do the same job and are often drawn either way (a nav link with a pill background reads as a
# button; a framed image as a card): they may pair, for half credit, after same-kind pairs are taken.
NEAR = {frozenset(("link", "button")), frozenset(("link", "text")), frozenset(("image", "card"))}


class Comp(BaseModel):
    kind: str
    level: int = 0
    x: int
    y: int
    w: int
    h: int
    fs: float = 16
    fw: float = 400
    lh: float = 0
    ls: float = 0
    tt: str = ""
    color: str = "#000000"
    bg: str | None = None
    radius: int = 0
    pad: list[int] = [0, 0, 0, 0]
    border: int = 0
    shadow: bool = False
    chars: int = 0  # text pieces: how many characters (never the text itself)
    tw: int = 0  # text pieces: how wide the words actually run (px), often narrower than the box
    tx: int = 0  # text pieces: where the words start inside the box (px from its left edge)
    lines: list[dict[str, float]] = []  # per-line glyph rectangles relative to the component
    align: str = "left"
    media_role: str = ""  # image / logo / icon; kept as kind=image for the build/matcher
    vector: dict | None = None  # allowlisted monochrome SVG geometry, never raw markup
    clip: dict[str, float] | None = None  # visible intersection with ancestor overflow boxes
    media: str = ""  # images: img / svg / video / canvas (3D, WebGL) / picture / mockup (an app screen in HTML) / div
    sel: str | None = None  # rebuilt page only: a stable selector inside its section
    i: int | None = None  # index within its section (data-cs-comp / data-cs-ref attribute)


class Pair(BaseModel):
    ref: Comp
    built: Comp
    diffs: list[str] = []  # human-readable differences ("cỡ chữ 64→48px")


class SectionCompare(BaseModel):
    id: str
    name: str = ""
    score: float  # 0-100
    parts: dict[str, float]  # components, layout, style, height (each 0-1)
    matched: int
    missing: dict[str, int]  # kind -> how many reference components have no counterpart
    extra: dict[str, int]
    diffs: list[str] = []
    ref_height: int = 0
    built_height: int = 0
    effects_missing: list[str] = []
    ref_image: str | None = None  # artifact file names (compare/<id>-ref.jpg)
    built_image: str | None = None


def comps(raw: list[dict]) -> list[Comp]:
    return [Comp(**c) for c in raw if c.get("kind") in KINDS]


def merge_blocks(per_block: dict[str, list[dict]], blocks: list[dict], sources: list[int],
                 widened: dict[str, dict] | None = None) -> tuple[list[dict], dict | None]:
    """Components of a section made of several reader blocks, positioned relative to the section box.
    `widened`: block boxes as COMPONENTS_JS returned them (grown sideways to cover their pieces)."""
    picked = [{**blocks[i]["features"], **{k: v for k, v in ((widened or {}).get(str(blocks[i]["features"].get("index"))) or {}).items()
                                         if k in ("left", "width", "band", "bg", "page")}}
              for i in sources if 0 <= i < len(blocks)]
    if not picked:
        return [], None
    top = min(f.get("top", 0) for f in picked)
    left = min(f.get("left", 0) for f in picked)
    bottom = max(f.get("top", 0) + f.get("height", 0) for f in picked)
    right = max(f.get("left", 0) + f.get("width", 1440) for f in picked)
    out: list[dict] = []
    for f in picked:
        for c in per_block.get(str(f.get("index")), []):
            out.append({**c, "x": c["x"] + f.get("left", 0) - left, "y": c["y"] + f.get("top", 0) - top})
    band = sum(bool(f.get("band")) for f in picked) > len(picked) / 2
    paints = [f["bg"] for f in picked if f.get("bg")]
    bg = max(set(paints), key=paints.count) if paints else None
    page = next((f["page"] for f in picked if f.get("page")), None)
    return out, {"top": top, "left": left, "width": right - left, "height": bottom - top, "band": band,
                 "bg": bg, "page": page}


# ------------------------------------------------------------------ matching

def _cost(a: Comp, b: Comp, ha: float, hb: float, wa: float, wb: float) -> float:
    return abs(a.y / ha - b.y / hb) + abs((a.x + a.w / 2) / wa - (b.x + b.w / 2) / wb) * 0.7 \
        + abs(a.w / wa - b.w / wb) * 0.3


def match(ref: list[Comp], built: list[Comp], ref_box: dict, built_box: dict) -> tuple[list[Pair], list[Comp], list[Comp]]:
    """Same-kind pairs by nearest relative position (greedy on the cost matrix). Headings pair across
    levels; everything else only with its own kind."""
    ha, hb = max(ref_box.get("height", 1), 1), max(built_box.get("height", 1), 1)
    wa, wb = max(ref_box.get("width", 1), 1), max(built_box.get("width", 1), 1)
    cands = []
    for i, a in enumerate(ref):
        for j, b in enumerate(built):
            if a.kind != b.kind and frozenset((a.kind, b.kind)) not in NEAR:
                continue
            c = _cost(a, b, ha, hb, wa, wb) + (0 if a.kind == b.kind else 0.6)  # same kind always first
            if c < (0.6 if a.kind == b.kind else 1.0):
                cands.append((c, i, j))
    cands.sort()
    used_a, used_b, pairs = set(), set(), []
    for _, i, j in cands:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        pairs.append(Pair(ref=ref[i], built=built[j], diffs=differences(ref[i], built[j])))
    pairs.sort(key=lambda p: (p.ref.y, p.ref.x))
    return pairs, [a for i, a in enumerate(ref) if i not in used_a], [b for j, b in enumerate(built) if j not in used_b]


def differences(a: Comp, b: Comp) -> list[str]:
    """What a person would see differ between the two (reference first)."""
    out = [] if a.kind == b.kind else [f"{KIND_LABEL[a.kind].lower()} ở trang mẫu, {KIND_LABEL[b.kind].lower()} ở bản dựng"]
    if a.kind in ("heading", "text", "link", "button"):
        if abs(a.fs - b.fs) > max(1.0, a.fs * 0.05):
            out.append(f"cỡ chữ {a.fs:g}→{b.fs:g}px")
        if abs(a.fw - b.fw) >= 100:
            out.append(f"độ đậm {a.fw:.0f}→{b.fw:.0f}")
        if abs(a.ls - b.ls) > 0.4:
            out.append(f"giãn chữ {a.ls:g}→{b.ls:g}px")
        if a.lh and b.lh and abs(a.lh - b.lh) > 0.12:
            out.append(f"dãn dòng {a.lh:g}→{b.lh:g}")
        if a.tt != b.tt:
            out.append("chữ hoa" if a.tt else "bỏ chữ hoa")
    if a.kind in ("button", "input", "card", "image") and abs(a.radius - b.radius) > 2:
        out.append(f"bo góc {a.radius}→{b.radius}px")
    if a.kind == "button":
        if abs(a.pad[0] - b.pad[0]) > 2 or abs(a.pad[1] - b.pad[1]) > 3:
            out.append(f"đệm nút {a.pad[0]}/{a.pad[1]}→{b.pad[0]}/{b.pad[1]}px")
    if a.kind == "card":
        if a.shadow != b.shadow:
            out.append("đổ bóng" if a.shadow else "bỏ đổ bóng")
        if (a.border > 0) != (b.border > 0):
            out.append("viền" if a.border else "bỏ viền")
    if abs(a.w - b.w) > max(24, a.w * 0.15):
        out.append(f"rộng {a.w}→{b.w}px")
    return out


# ------------------------------------------------------------------ scoring

def _iou(a: Comp, b: Comp, ha: float, hb: float, wa: float, wb: float) -> float:
    ax0, ay0, ax1, ay1 = a.x / wa, a.y / ha, (a.x + a.w) / wa, (a.y + a.h) / ha
    bx0, by0, bx1, by1 = b.x / wb, b.y / hb, (b.x + b.w) / wb, (b.y + b.h) / hb
    ix = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    iy = max(0.0, min(ay1, by1) - max(ay0, by0))
    inter = ix * iy
    union = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter
    if union <= 0:
        return 0.0
    # Small components barely overlap even when placed right: soften with the centre distance.
    centre = 1 - min(1.0, abs((ax0 + ax1) - (bx0 + bx1)) / 2 + abs((ay0 + ay1) - (by0 + by1)) / 2)
    return max(inter / union, centre * 0.8)


def _style(p: Pair) -> float:
    a, b = p.ref, p.built
    parts = []
    if a.kind in ("heading", "text", "link", "button"):
        parts.append(min(a.fs, b.fs) / max(a.fs, b.fs, 1))
        parts.append(1.0 if abs(a.fw - b.fw) < 100 else 0.6)
    if a.kind in ("button", "input", "card", "image"):
        parts.append(max(0.0, 1 - abs(a.radius - b.radius) / 24))
    if a.kind == "card":
        parts.append(1.0 if a.shadow == b.shadow else 0.7)
    return sum(parts) / len(parts) if parts else 1.0


def section_score(sid: str, ref: list[Comp], built: list[Comp], ref_box: dict, built_box: dict,
                  name: str = "") -> tuple[SectionCompare, list[Pair]]:
    pairs, missing, extra = match(ref, built, ref_box, built_box)
    ha, hb = max(ref_box.get("height", 1), 1), max(built_box.get("height", 1), 1)
    wa, wb = max(ref_box.get("width", 1), 1), max(built_box.get("width", 1), 1)
    w_ref = sum(WEIGHTS[c.kind] for c in ref) or 1
    w_built = sum(WEIGHTS[c.kind] for c in built) or 1
    credit = {id(p): (1.0 if p.ref.kind == p.built.kind else 0.5) for p in pairs}
    w_pair = sum(WEIGHTS[p.ref.kind] * credit[id(p)] for p in pairs)
    components = w_pair / max(w_ref, w_built) if (ref or built) else 1.0
    # Placement and style are judged over every reference component: a missing one counts as wrong.
    layout = (sum(_iou(p.ref, p.built, ha, hb, wa, wb) * WEIGHTS[p.ref.kind] * credit[id(p)] for p in pairs) / w_ref) if ref else 1.0
    style = (sum(_style(p) * WEIGHTS[p.ref.kind] * credit[id(p)] for p in pairs) / w_ref) if ref else 1.0
    height = min(ha, hb) / max(ha, hb)
    parts = {"components": round(components, 3), "layout": round(layout, 3), "style": round(style, 3), "height": round(height, 3)}
    score = 100 * (0.40 * components + 0.30 * layout + 0.20 * style + 0.10 * height)

    def count(items: list[Comp]) -> dict[str, int]:
        out: dict[str, int] = defaultdict(int)
        for c in items:
            out[c.kind] += 1
        return dict(out)

    # The same difference on several pieces reads once, with how many (and stays a unique line).
    same = Counter(f"{KIND_LABEL[p.ref.kind]}{' h' + str(p.ref.level) if p.ref.level else ''}: " + ", ".join(p.diffs)
                   for p in pairs if p.diffs)
    diffs = [line + (f" (×{n})" if n > 1 else "") for line, n in same.items()]
    for kind, n in count(missing).items():
        diffs.append(f"thiếu {n} {KIND_LABEL[kind].lower()} so với trang mẫu")
    for kind, n in count(extra).items():
        diffs.append(f"thừa {n} {KIND_LABEL[kind].lower()}")
    return SectionCompare(id=sid, name=name, score=round(score, 1), parts=parts, matched=len(pairs),
                          missing=count(missing), extra=count(extra), diffs=diffs[:12],
                          ref_height=int(ha), built_height=int(hb)), pairs


def page_score(sections: list[SectionCompare]) -> float:
    """Height-weighted mean of the section scores (tall sections matter more)."""
    total = sum(max(s.ref_height, 1) for s in sections)
    return round(sum(s.score * max(s.ref_height, 1) for s in sections) / total, 1) if total else 0.0


# ------------------------------------------------------------------ tuning

_SAFE_SEL = re.compile(r'^(\[data-swarm-id="[a-z0-9-]{1,64}"\]|[a-z][a-z0-9]*(\.[a-z][a-z0-9-]*){0,2})$')


def _median(values: list[float]) -> float:
    return statistics.median(values)


def tune_rules(section_id: str, pairs: list[Pair], page: str = "") -> dict[str, dict[str, str]]:
    """{selector: {property: value}} that move the rebuilt components to the reference's measured style.
    One value per selector (the median over its pairs), so a row of cards stays consistent."""
    scope = (f'[data-swarm-page="{page}"] ' if page else "") + f'[data-swarm-section="{section_id}"]'
    by_sel: dict[str, list[Pair]] = defaultdict(list)
    for p in pairs:
        if p.built.sel and _SAFE_SEL.match(p.built.sel):
            by_sel[p.built.sel].append(p)
    rules: dict[str, dict[str, str]] = {}
    for sel, group in by_sel.items():
        a = [p.ref for p in group]
        b = [p.built for p in group]
        kind = b[0].kind  # floors (body ≥16px, tap targets) follow what the element is on the rebuild
        same = all(p.ref.kind == p.built.kind for p in group)  # near-kind pairs only tune the type
        props: dict[str, str] = {}
        if kind in ("heading", "text", "link", "button"):
            fs_a, fs_b = _median([c.fs for c in a]), _median([c.fs for c in b])
            # Body text never goes under 16px (standards ch.7, QA): only headings follow the reference down.
            floor = 16 if kind == "text" else 12  # nav links, labels and buttons are short: their own size
            if abs(fs_a - fs_b) > max(1.0, fs_a * 0.05) and fs_a >= floor:
                props["font-size"] = f"{fs_a:g}px"
            fw_a, fw_b = _median([c.fw for c in a]), _median([c.fw for c in b])
            if (fw_a >= 550) != (fw_b >= 550):
                props["font-weight"] = "600" if fw_a >= 550 else "400"  # two weights per family (§2.2)
            ls_a, ls_b = _median([c.ls for c in a]), _median([c.ls for c in b])
            if abs(ls_a - ls_b) > 0.4:
                props["letter-spacing"] = f"{ls_a:g}px"
            lhs = [c.lh for c in a if c.lh]
            if lhs and kind != "button":
                lh_a = _median(lhs)
                lh_b = _median([c.lh for c in b if c.lh] or [lh_a])
                # Long text keeps a readable leading (QA: ≥1.4 for body copy).
                lh_a = max(lh_a, 1.4) if kind == "text" else max(lh_a, 0.9)
                if abs(lh_a - lh_b) > 0.12:
                    props["line-height"] = f"{lh_a:g}"
            tt = {c.tt for c in a}
            if len(tt) == 1 and tt != {c.tt for c in b}:
                props["text-transform"] = tt.pop() or "none"
        if same and kind in ("button", "input", "card", "image"):
            r_a, r_b = _median([c.radius for c in a]), _median([c.radius for c in b])
            if abs(r_a - r_b) > 2:
                props["border-radius"] = f"{r_a:.0f}px"
        if same and kind == "button":
            # Only ever larger: tap targets stay ≥48px (QA), so a smaller reference button keeps our padding.
            t_a, t_b = _median([c.pad[0] for c in a]), _median([c.pad[0] for c in b])
            l_a, l_b = _median([c.pad[1] for c in a]), _median([c.pad[1] for c in b])
            if t_a > t_b + 2 or l_a > l_b + 3:
                props["padding"] = f"{round(max(t_a, t_b) / 4) * 4:.0f}px {round(max(l_a, l_b) / 4) * 4:.0f}px"
        if same and kind == "card":
            shadow = sum(c.shadow for c in a) > len(a) / 2
            if shadow != (sum(c.shadow for c in b) > len(b) / 2):
                props["box-shadow"] = "var(--shadow-md)" if shadow else "none"
            border = sum(c.border > 0 for c in a) > len(a) / 2
            if border != (sum(c.border > 0 for c in b) > len(b) / 2):
                props["border"] = "1px solid var(--border-subtle)" if border else "0"
        if props:
            rules[f"{scope} {sel}"] = props
    return rules


def render_rules(blocks: dict[str, dict[str, dict[str, str]]]) -> str:
    """match.css body: one desktop block per section (latest measurement wins per selector)."""
    out = []
    for sid, rules in blocks.items():
        if not rules:
            continue
        body = "\n".join(f"  {sel} {{ " + " ".join(f"{k}: {v};" for k, v in props.items()) + " }"
                         for sel, props in rules.items())
        out.append(f"/* {sid} */\n{DESKTOP} {{\n{body}\n}}")
    return "\n".join(out)


def merge_rules(old: dict[str, dict[str, str]], new: dict[str, dict[str, str]]) -> tuple[dict[str, dict[str, str]], int]:
    """Merge a section's new rules into its old ones; returns (merged, how many properties changed)."""
    merged = {sel: dict(props) for sel, props in old.items()}
    changed = 0
    for sel, props in new.items():
        cur = merged.setdefault(sel, {})
        for k, v in props.items():
            if cur.get(k) != v:
                cur[k] = v
                changed += 1
    return merged, changed


def crew_of(kind: str) -> str:
    return next(c for c, (_, _, kinds) in CREWS.items() if kind in kinds)


def render_compare(result: dict, url: str) -> str:
    """COMPARE.md: the 1:1 acceptance, section by section."""
    lines = [f"# Nghiệm thu 1:1 với {url}", "",
             f"**Giống {result.get('total', 0):.0f}%** (trung bình theo chiều cao từng section) · "
             f"{result.get('rounds', 0)} vòng tinh chỉnh · đã chỉnh {result.get('tuned_total', result.get('tuned', 0))} thuộc tính.", "",
             "Mỗi section: component (tiêu đề, chữ, link, nút, ảnh, ô nhập, thẻ) của trang mẫu được ghép với component "
             "cùng loại ở vị trí gần nhất trên bản dựng. Điểm = 40% đủ component · 30% vị trí và kích thước · "
             "20% kiểu chữ, bo góc, đổ bóng · 10% chiều cao section. Đây là chỉ số component/style; nội dung và tài nguyên được kiểm chứng riêng.", "",
             "| Section | Giống | Component | Vị trí | Kiểu | Cao (mẫu → dựng) |", "|---|---|---|---|---|---|"]
    for s in result.get("sections", []):
        pr = s["parts"]
        lines.append(f"| {s.get('name') or s['id']} | {s['score']:.0f}% | {pr['components'] * 100:.0f}% | {pr['layout'] * 100:.0f}% | "
                     f"{pr['style'] * 100:.0f}% | {s['ref_height']} → {s['built_height']}px |")
    lines.append("")
    for s in result.get("sections", []):
        notes = s.get("diffs", []) + [f"thiếu hiệu ứng: {e}" for e in s.get("effects_missing", [])]
        if notes:
            lines.append(f"## {s.get('name') or s['id']}")
            lines += [f"- {d}" for d in notes]
            lines.append("")
    return "\n".join(lines)
