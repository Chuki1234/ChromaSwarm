/*
 * Creative layout probe (Creative builds only; qa/creative_layout.py). Read-only measurements of how parts sit
 * beside each other: rows of figures, rows of equal cells, empty bands. Kept apart from qa_probe.js (shared with
 * Clone): a Clone copies its reference's layout, uneven or not, so these rules never run on it.
 */
(() => {
  const px = v => parseFloat(v) || 0;
  function cssPath(el) {
    if (el.dataset?.swarmId) return `[data-swarm-id="${CSS.escape(el.dataset.swarmId)}"]`;
    if (el.id) return `#${CSS.escape(el.id)}`;
    const parts = [];
    for (let n = el; n && n.nodeType === 1 && n !== document.body; n = n.parentElement) {
      if (n.dataset?.swarmSection) { parts.unshift(`[data-swarm-section="${CSS.escape(n.dataset.swarmSection)}"]`); break; }
      let i = 1;
      for (let s = n.previousElementSibling; s; s = s.previousElementSibling) if (s.tagName === n.tagName) i++;
      parts.unshift(`${n.tagName.toLowerCase()}:nth-of-type(${i})`);
    }
    return parts.join(" > ") || "body";
  }
  const visible = el => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  };
  const ownText = el => [...el.childNodes].filter(c => c.nodeType === 3).map(c => c.textContent).join("").trim();
  const inHScroller = el => {
    for (let n = el.parentElement; n && n !== document.body; n = n.parentElement) {
      const o = getComputedStyle(n).overflowX;
      if ((o === "auto" || o === "scroll") && n.scrollWidth > n.clientWidth) return true;
    }
    return false;
  };

    // A row of figures (dl.metrics): every value on one line, every label starting level with its neighbours'.
    const uneven = [];
    for (const list of document.querySelectorAll(".metrics")) {
      const rows = new Map();
      for (const m of list.children) {
        const dt = m.querySelector("dt"), dd = m.querySelector("dd");
        if (!dt || !visible(m)) continue;
        const key = Math.round(m.getBoundingClientRect().top / 4);
        (rows.get(key) ?? rows.set(key, []).get(key)).push({ dt, dd });
      }
      for (const row of rows.values()) {
        if (row.length < 2) continue;
        const lines = row.map(({ dt }) => {  // lines of the value's own words (an icon above them is not a line)
          const tops = new Set(), walk = document.createTreeWalker(dt, NodeFilter.SHOW_TEXT);
          for (let n = walk.nextNode(); n; n = walk.nextNode()) {
            if (!n.textContent.trim()) continue;
            const r = document.createRange(); r.selectNodeContents(n);
            for (const b of r.getClientRects()) if (b.width > 1) tops.add(Math.round(b.top / 4));
          }
          return tops.size;
        });
        const tops = row.filter(x => x.dd).map(({ dd }) => Math.round(dd.getBoundingClientRect().top));
        const spread = tops.length > 1 ? Math.max(...tops) - Math.min(...tops) : 0;
        if (Math.max(...lines) > 1 || spread > 4) {
          uneven.push({ selector: cssPath(list), lines, spread });
          break;
        }
      }
    }
    // Any row of equal siblings (cards, columns, plans, steps): their first parts start level and their buttons sit
    // level. Equal width marks a real row; a mixed-size bento or a lead tile spanning rows is laid out unevenly on purpose.
    const misaligned = [], seenRow = new Set();
    for (const box of document.querySelectorAll("main *, section *")) {
      const d = getComputedStyle(box).display;
      if (!/grid|flex/.test(d) || seenRow.has(box) || inHScroller(box) || box.closest("header, footer, nav, [role=dialog]")) continue;
      const kids = [...box.children].filter(k => visible(k) && k.children.length);
      if (kids.length < 2) continue;
      const rows = new Map();
      for (const k of kids) {
        const cs = getComputedStyle(k), r = k.getBoundingClientRect();
        if (/^span [2-9]/.test(cs.gridRowStart) || /^span [2-9]/.test(cs.gridRowEnd)) continue;
        const key = Math.round(r.top / 4);
        (rows.get(key) ?? rows.set(key, []).get(key)).push(k);
      }
      for (const row of rows.values()) {
        if (row.length < 2) continue;
        const ws = row.map(k => k.getBoundingClientRect().width), sig = k => [...k.children].map(c => c.tagName).join(",");
        if (Math.max(...ws) - Math.min(...ws) > 4 || ws[0] < 120 || new Set(row.map(sig)).size > 1) continue;
        const spread = xs => xs.length > 1 ? Math.round(Math.max(...xs) - Math.min(...xs)) : 0;
        const firsts = row.map(k => k.firstElementChild).filter(visible).map(e => e.getBoundingClientRect().top);
        const acts = row.map(k => [...k.querySelectorAll("a.btn, button.btn, .btn")].pop()).filter(e => e && visible(e))
          .map(e => e.getBoundingClientRect().top);
        const start = firsts.length === row.length ? spread(firsts) : 0, act = acts.length === row.length ? spread(acts) : 0;
        if (start > 4 || act > 4) { misaligned.push({ selector: cssPath(box), start, actions: act }); seenRow.add(box); break; }
      }
    }
    // Empty bands: a stretch of the page, taller than half a screen, with nothing in it (no words, picture or control).
    // Opacity is ignored here: a block waiting for its reveal is still content.
    const present = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && el.checkVisibility({ visibilityProperty: true }); };
    const spans = [...document.body.querySelectorAll("*")].filter(el =>
      !/^(SCRIPT|STYLE|NOSCRIPT|CHROMASWARM-OVERLAY)$/.test(el.tagName) && present(el) &&
      (ownText(el) || /^(IMG|SVG|VIDEO|CANVAS|PICTURE|INPUT|BUTTON|SELECT|TEXTAREA|IFRAME)$/i.test(el.tagName) ||
       el.getAttribute("role") === "img" ||  // a drawn picture (the product preview): its insides are hidden from readers
       getComputedStyle(el).backgroundImage !== "none"))
      .map(el => { const r = el.getBoundingClientRect(); return [r.top + scrollY, r.bottom + scrollY]; }).sort((a, b) => a[0] - b[0]);
    const voids = [], limit = Math.max(360, innerHeight * 0.5);
    let reach = spans.length ? spans[0][1] : 0;
    for (const [top, bottom] of spans) {
      if (top - reach > limit) voids.push({ from: Math.round(reach), to: Math.round(top), gap: Math.round(top - reach) });
      reach = Math.max(reach, bottom);
    }
  return { uneven, misaligned, voids };
})()
