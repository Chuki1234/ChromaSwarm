// Creative suite probe (qa/creative_suite.py): read-only measurements of a built page at the current width.
// Returns geometry and counts only; the Python side turns them into pass / fail checks.
(expect) => {
  // The page's own width: the window less any scrollbar gutter the page reserves (`scrollbar-gutter: stable` takes
  // 15px in a browser with classic scrollbars, whatever the host's mouse setting is when the browser starts).
  const vw = document.documentElement.getBoundingClientRect().width, vh = innerHeight;
  const shown = (el) => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && +cs.opacity !== 0;
  };
  const text = (el) => (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
  const fold = (s) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d");
  const sections = [...document.querySelectorAll("[data-swarm-section]")];
  const top = (el) => el.getBoundingClientRect().top + scrollY;

  // Does the page fill the window? The page itself spans it (no empty band beside it), and every section
  // either spans it or is an inset card (glass / floating header) with the same small margin on both sides.
  const sideGap = Math.max(64, vw * 0.06);
  const pageNarrow = document.body.getBoundingClientRect().width < vw - 1;
  const narrow = sections.filter((s) => {
    if (!shown(s)) return false;
    const r = s.getBoundingClientRect(), left = r.left, right = vw - r.right;
    return Math.abs(left - right) > 4 || left > sideGap || right > sideGap;
  }).map((s) => s.getAttribute("data-swarm-section"));
  if (pageNarrow) narrow.unshift("body");

  // Headings: one h1, no skipped level (h2 -> h4).
  const heads = [...document.querySelectorAll("h1,h2,h3,h4,h5,h6")].filter(shown);
  const levels = heads.map((h) => +h.tagName[1]);
  const skips = levels.filter((l, i) => i > 0 && l > levels[i - 1] + 1).length;

  // The user's main action: a control whose words are the CTA they asked for.
  const controls = [...document.querySelectorAll("a, button, [role=button], input[type=submit]")].filter(shown);
  const want = fold(expect.cta || "");
  const ctas = want ? controls.filter((c) => fold(text(c) || c.value || "").includes(want)) : [];
  const ctaAbove = ctas.some((c) => top(c) < vh);
  const header = document.querySelector('[data-swarm-section="site-header"]') || document.querySelector("header");
  const brand = !!header && fold(text(header) + " " + [...header.querySelectorAll("img[alt]")].map((i) => i.alt).join(" "))
    .includes(fold(expect.brand || "\u0000"));

  // Pictures: broken, missing alt, the same photo in two places.
  const imgs = [...document.querySelectorAll("img")];
  const broken = imgs.filter((i) => i.complete && i.naturalWidth === 0 && i.getAttribute("src")).length;
  const noAlt = imgs.filter((i) => !i.hasAttribute("alt") && i.getAttribute("aria-hidden") !== "true").length;
  const big = imgs.filter((i) => shown(i) && i.getBoundingClientRect().width >= 96 && i.currentSrc);
  const bySrc = {};
  for (const i of big) (bySrc[i.currentSrc] ||= new Set()).add(i.closest("[data-swarm-section]")?.getAttribute("data-swarm-section") || "?");
  const dupWhere = Object.entries(bySrc).filter(([, s]) => s.size > 1).map(([src, s]) => `${src.split("/").pop().slice(0, 40)} in ${[...s].join(", ")}`);
  const dupImages = dupWhere.length;
  // each card's photo with the card's own name (its alt), for "does the photo show what the card says"
  const cardPhotos = big.filter((i) => i.closest('[data-swarm-role="card"]'))
    .map((i) => ({ alt: i.alt || "", src: i.currentSrc.split("?")[0].split("/").pop() }));

  // Product interface mockups (.pp): two windows showing the same thing = one picture repeated.
  const screens = [...document.querySelectorAll(".pp")].filter(shown).map((p) => text(p));
  const dupScreens = screens.length - new Set(screens).size;
  const dupScreenText = screens.filter((s, i) => screens.indexOf(s) !== i).map((s) => s.slice(0, 50));

  // Type, weight and radius steps actually painted on text and boxes.
  const textEls = [...document.querySelectorAll("h1,h2,h3,h4,h5,h6,p,li,a,button,span,label,small,strong,td,th,dt,dd")]
    .filter((e) => shown(e) && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
  const sizes = new Set(), weights = new Set(), radii = new Set();
  for (const e of textEls) { const cs = getComputedStyle(e); sizes.add(Math.round(parseFloat(cs.fontSize))); weights.add(cs.fontWeight); }
  for (const e of document.querySelectorAll("main *")) {
    if (!shown(e)) continue;
    const r = parseFloat(getComputedStyle(e).borderTopLeftRadius);
    if (r > 0 && r < 999) radii.add(Math.round(r));
  }

  // Reading: body text size and line length (characters per line, by the font's own average glyph width).
  const paras = [...document.querySelectorAll("main p")].filter((p) => shown(p) && text(p).length > 60);
  let smallBody = 0, longest = 0, longestText = "";
  const probe = document.createElement("span");
  probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap";
  probe.textContent = "the quick brown fox jumps over a lazy dog ";
  for (const p of paras) {
    const cs = getComputedStyle(p);
    if (parseFloat(cs.fontSize) < 16 && !p.closest(".t-caption, small, figcaption")) smallBody++;  // captions may be smaller
    probe.style.font = cs.font;
    p.appendChild(probe);
    const ch = probe.getBoundingClientRect().width / probe.textContent.length;
    probe.remove();
    // the longest line actually painted (not the box: a short line in a wide box is still short)
    const range = document.createRange();
    range.selectNodeContents(p);
    const lines = {};
    for (const r of range.getClientRects()) {
      if (!r.width) continue;
      const k = Math.round(r.top);
      const l = (lines[k] ||= { left: r.left, right: r.right });
      l.left = Math.min(l.left, r.left); l.right = Math.max(l.right, r.right);
    }
    const widest = Math.max(0, ...Object.values(lines).map((l) => l.right - l.left));
    const n = ch > 0 ? Math.round(widest / ch) : 0;
    if (n > longest) { longest = n; longestText = text(p).slice(0, 60); }
  }

  // Touch: controls (not links inside running text) smaller than a fingertip.
  const tiny = controls.filter((c) => {
    if (c.tagName === "A" && c.closest("p, li") && !c.closest("nav, header, footer")) return false;
    const r = c.getBoundingClientRect();
    return r.height < 44 || r.width < 44;
  });
  const smallTaps = tiny.length;
  const smallWhere = tiny.slice(0, 6).map((c) => {
    const r = c.getBoundingClientRect();
    return `${c.getAttribute("data-swarm-id") || c.tagName.toLowerCase() + "." + [...c.classList].join(".")} ${Math.round(r.width)}×${Math.round(r.height)}`;
  });

  const doc = document.documentElement;
  return {
    width: vw, height: Math.round(doc.scrollHeight),
    overflow: Math.max(0, doc.scrollWidth - doc.clientWidth),
    sections: sections.map((s) => s.getAttribute("data-swarm-section")),
    narrow, h1: levels.filter((l) => l === 1).length, headingSkips: skips,
    ctaFound: ctas.length, ctaAbove, brand,
    broken, noAlt, dupImages, dupWhere, cardPhotos, screens: screens.length, dupScreens, dupScreenText,
    typeSizes: [...sizes].sort((a, b) => a - b), weights: [...weights].sort(), radii: [...radii].sort((a, b) => a - b),
    smallBody, longestLine: longest, longestText, smallTaps, smallWhere,
    sampleNotes: (document.body.innerText.match(/mẫu\s+—/gi) || []).length,
  };
}
