"""Section templates only Creative builds (owner: Creative).

Split out of `nextjs.py` (shared with Clone) so Creative design work stays in a Creative file: the open heroes
(overlay, editorial, centered), the promises strip, the picker, the catalog header and load-more, the product page
and the work list. Clone never produces these structures (its reader maps a reference onto the shared ones).
The shared helpers (`_js`, `_component`, `_root`, …) stay in `nextjs.py`; this module registers its templates
into `nextjs.BY_STRUCTURE` / `BY_ID` and appends its CSS to `nextjs.BASE_CSS` when it is imported.
"""

from __future__ import annotations

import json
import re

from chromaswarm.agents.planner import Section
from chromaswarm.developer import nextjs as _nx
from chromaswarm.developer.content import PageCopy
from chromaswarm.developer.nextjs import _amount, _component, _hero_visual, _js, _root, list_heading


def _lead(c: PageCopy) -> str:
    """The hero's lead in two tones when it has a clear first clause: the point dark, the explanation grey
    (Creative only; split in the page, so the content file keeps one editable sentence)."""
    text = _js(c.subhead)
    if not c.mark:
        return f"{{{text}}}"
    return ("{((t: string) => { const i = t.search(/[,.;:]\\s/); return i >= 16 && t.length - i > 16 ? "
            "<><span className=\"lead-key\">{t.slice(0, i + 1)}</span>{t.slice(i + 1)}</> : t; })(" + text + ")}")


def _hero_overlay(s: Section, c: PageCopy) -> str:
    """Full-bleed photo, dark scrim, copy on the photo (MODERN_UI_REFERENCES: Chamberlain, Marou)."""
    mcp = ' data-swarm-mcp="2d-css"' if s.effect or s.motion else ""
    jsx = f'''<section data-swarm-section="{s.id}"{mcp} className="s-hero-overlay">
      <Art label={{{_js(c.brand, "image_alt")}}} ratio="auto" sizes="100vw" />
      <div className="hero-scrim" aria-hidden />
      <div className="container hero-overlay-copy"><div className="hero-copy-panel">
        <p className="eyebrow on-photo">{{{_js(c.eyebrow or c.brand)}}}</p>
        <h1 className="t-display on-photo">{{{_js(c.headline)}}}</h1>
        <p className="t-lead on-photo">{{{_js(c.subhead)}}}</p>
        <div className="row">
          <button type="button" className="btn btn-inverse" data-swarm-id="cta-primary" data-swarm-role="button"
            onClick={{() => openOrder()}}>{{{_js(c.cta)}}}</button>
          <a href="{c.more_href}" className="link-arrow on-photo" data-swarm-id="cta-secondary" data-swarm-role="link">{c.cta_secondary} <span aria-hidden>→</span></a>
        </div>
      </div></div>
    </section>'''
    return _component(s, jsx, client=True)


def _hero_editorial(s: Section, c: PageCopy) -> str:
    """Very large headline across the page, copy + actions in a row, wide photo below (Linear); software without
    a screenshot shows its own interface there, as the other heroes do."""
    inner = f'''        <div className="hero-editorial">
          <p className="eyebrow">{{{_js(c.eyebrow or c.brand)}}}</p>
          <h1 className="t-display t-display-wide">{{{_js(c.headline)}}}</h1>
          <div className="hero-editorial-row">
            <p className="t-lead">{_lead(c)}</p>
            <div className="row">
              <button type="button" className="btn btn-primary" data-swarm-id="cta-primary" data-swarm-role="button"
                onClick={{() => openOrder()}}>{{{_js(c.cta)}}}</button>
              <a href="{c.more_href}" className="link-arrow" data-swarm-id="cta-secondary" data-swarm-role="link">{c.cta_secondary} <span aria-hidden>→</span></a>
            </div>
          </div>
          {_hero_visual(c, 'ratio="21 / 9" sizes="100vw"')}
        </div>'''
    return _component(s, _root(s, "s-hero-editorial", inner), client=True)


def _hero_centered(s: Section, c: PageCopy) -> str:
    """Centred short copy above one large product photo on a quiet panel (Apple product pages)."""
    inner = f'''        <div className="hero-centered">
          <p className="eyebrow">{{{_js(c.eyebrow or c.brand)}}}</p>
          <h1 className="t-display">{{{_js(c.headline)}}}</h1>
          <p className="t-lead">{_lead(c)}</p>
          <div className="row center">
            <button type="button" className="btn btn-primary" data-swarm-id="cta-primary" data-swarm-role="button"
              onClick={{() => openOrder()}}>{{{_js(c.cta)}}}</button>
            <a href="{c.more_href}" className="link-arrow" data-swarm-id="cta-secondary" data-swarm-role="link">{c.cta_secondary} <span aria-hidden>→</span></a>
          </div>
          <div className="hero-panel">{_hero_visual(c, 'ratio="16 / 9" sizes="(min-width: 1024px) 80vw, 100vw"')}</div>
        </div>'''
    return _component(s, _root(s, "s-hero-centered", inner), client=True)


def _usp(s: Section, c: PageCopy) -> str:
    points = c.usp or [f for _, f in c.facts][:4]
    inner = '''        <ul className="usp">
          {POINTS.map((p) => (
            <li key={p} className="usp-item">
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden><path d="m4.5 10.5 3.5 3.5 7.5-8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
              <span className="t-body">{p}</span>
            </li>
          ))}
        </ul>'''
    return _component(s, _root(s, "s-usp", inner), prelude=f"\nconst POINTS = {_js(points)};\n")


def _picker(s: Section, c: PageCopy) -> str:
    """Pick one option (skin type, need...) -> three recommended products appear beside it."""
    options = c.quiz_options or [cat for cat in c.categories[:3]] or ["Lựa chọn 1", "Lựa chọn 2", "Lựa chọn 3"]
    items = [i.model_dump() for i in c.items]
    inner = '''        <div className="picker">
          <div className="stack">
            <div className="section-head"><p className="eyebrow">Gợi ý cho riêng bạn</p><h2 className="t-h2">Chọn nhu cầu của bạn, chúng tôi gợi ý bộ sản phẩm phù hợp</h2></div>
            <div className="picker-options" role="radiogroup" aria-label="Chọn nhu cầu">
              {OPTIONS.map((o, i) => (
                <button key={o} type="button" role="radio" aria-checked={pick === i} className={`tab${pick === i ? " is-active" : ""}`}
                  data-swarm-id={`quiz-option-${i + 1}`} data-swarm-role="tab" onClick={() => setPick(i)}>{o}</button>
              ))}
            </div>
          </div>
          <div className="picker-result" aria-live="polite">
            {[0, 1, 2].map((k) => {
              const it = ITEMS[(pick + k) % ITEMS.length];
              return (
                <article key={`${pick}-${k}`} className="product picker-card">
                  <Art label={it.name} src={it.image} ratio="1 / 1" tone={pick * 3 + k + 1} sizes="(min-width: 1024px) 16vw, 33vw" />
                  <h3 className="t-body picker-name">{it.name}</h3>
                  <span className="t-caption muted price">{it.price}</span>
                </article>
              );
            })}
          </div>
        </div>'''
    return _component(s, _root(s, "s-picker", inner), client=True,
                      prelude=f"\nconst OPTIONS = {_js(options)};\nconst ITEMS = {_js(items)};\n",
                      body="  const [pick, setPick] = useState(0);\n")


def _title_count(s: Section, c: PageCopy) -> str:
    inner = f'''        <div className="row between">
          <h1 className="t-h1">Tất cả sản phẩm <span className="t-body muted">{len(c.items)} sản phẩm</span></h1>
          <div className="row t-body sort-box"><Select id="sort-select" label="Sắp xếp" value={{sort}} options={{SORTS}} onChange={{(v) => {{
            setSort(v);
            const u = new URL(window.location.href); u.searchParams.set("xep", v);
            window.history.replaceState(null, "", u);  // the grid (its own section) reads it
            window.dispatchEvent(new Event("catalog:change"));
          }}}} /></div>
        </div>'''
    return _component(s, _root(s, "s-title", inner), client=True,
                      prelude='\nconst SORTS = [{ value: "new", label: "Mới nhất" }, { value: "asc", label: "Giá tăng dần" }, { value: "desc", label: "Giá giảm dần" }];\n', body='  const [sort, setSort] = useState("new");\n'
                      '  useEffect(() => {\n    const x = new URLSearchParams(window.location.search).get("xep");\n'
                      '    if (x === "asc" || x === "desc") setSort(x);\n  }, []);\n')


def _load_more(s: Section, c: PageCopy) -> str:
    inner = '''        <div className="row center">
          <p className="t-body muted" aria-live="polite">Đang hiển thị {Math.min(shown, TOTAL)} / {TOTAL} sản phẩm</p>
          {shown < TOTAL && <button type="button" className="btn btn-ghost" data-swarm-id="load-more" data-swarm-role="button" onClick={() => {
            const next = shown + 8; setShown(next);
            window.dispatchEvent(new CustomEvent("catalog:more", { detail: next }));  // the grid is its own section
          }}>Hiện thêm sản phẩm</button>}
        </div>'''
    return _component(s, _root(s, "s-more", inner), client=True, body="  const [shown, setShown] = useState(8);\n",
                      prelude=f"\nconst TOTAL = {len(c.items)};\n")


def _pdp_main(s: Section, c: PageCopy) -> str:
    # Every item of the list; a product card links here as ?sp=<name> and that one is shown (first by default).
    items = [{"name": i.name, "price": i.price, "note": i.note, "image": i.image, "amount": _amount(i.price) if c.shop else None}
             for i in c.items[:12]]
    inner = '''        <div className="split split-7-5">
          <div className="stack">
            <Art label={it.name} src={img === 0 ? it.image : undefined} tone={img} />
            <div className="row">
              {[0, 1, 2].map((i) => (
                <button key={i} type="button" className={img === i ? "thumb is-active" : "thumb"} aria-label={`Ảnh ${i + 1}`} aria-pressed={img === i}
                  data-swarm-id={`gallery-thumb-${i + 1}`} data-swarm-role="button" onClick={() => setImg(i)}><Art label="" src={i === 0 ? it.image : undefined} ratio="1 / 1" tone={i} /></button>
              ))}
            </div>
          </div>
          <div className="stack">
            <h1 className="t-h1">{it.name}</h1>
            <p><strong className="t-h3">{it.price}</strong></p>
            {it.note && <p className="t-body muted">{it.note}</p>}
            <div className="row" role="radiogroup" aria-label="Phân loại">
              {["S", "M", "L"].map((v, i) => (
                <button key={v} type="button" role="radio" aria-checked={variant === v} className={variant === v ? "filter is-active" : "filter"}
                  data-swarm-id={`variant-picker-${i + 1}`} data-swarm-role="tab" onClick={() => setVariant(v)}>{v}</button>
              ))}
            </div>
            {/* §6.4: the button is never disabled; a missing choice is explained instead */}
            <p id="variant-msg" className="t-caption" role="status">{missing && !variant ? "Chọn phân loại trước khi thêm vào giỏ" : ""}</p>
            <button type="button" className="btn btn-primary" data-swarm-id="add-to-cart" data-swarm-role="button"
              aria-describedby="variant-msg" onClick={add}>{added ? "Đã thêm vào giỏ" : it.amount && ORDER.cart ? "Thêm vào giỏ" : CTA}</button>
            {added && <a href={ORDER.cart} className="btn-link" data-swarm-id="pdp-view-cart" data-swarm-role="link">Xem giỏ hàng</a>}
          </div>
        </div>'''
    return _component(s, _root(s, "s-pdp", inner), client=True,
                      body='  const [pick, setPick] = useState(0);\n  const it = ITEMS[pick];\n'
                           '  const [img, setImg] = useState(0);\n  const [variant, setVariant] = useState("");\n'
                           '  const [added, setAdded] = useState(false);\n  const [missing, setMissing] = useState(false);\n'
                           '  useEffect(() => {\n    const sp = new URLSearchParams(window.location.search).get("sp");\n'
                           '    const n = ITEMS.findIndex((x) => x.name === sp);\n    if (n > 0) setPick(n);\n  }, []);\n'
                           # the chosen variant goes into the cart (developer/cart.py), or the order form without a cart page
                           '  const add = () => {\n    if (!variant) return setMissing(true);\n'
                           '    if (!it.amount || !ORDER.cart) return openOrder(it.name);\n'
                           '    addToCart({ name: `${it.name} · ${variant}`, price: it.amount, image: it.image });\n    setAdded(true);\n  };\n',
                      prelude=f"\nconst ITEMS = {_js(items)};\nconst CTA = {_js(c.cta)};\n")


def _work_list(s: Section, c: PageCopy) -> str:
    """Featured work as a list of names beside one large photo (studio sites): the hovered, focused or tapped name is
    dark and its photo shows, the others stay grey. The shown item opens its own page, else its order form."""
    items = [i.model_dump() for i in (c.cards or c.items)[:6]]
    eyebrow, title = list_heading(c)
    inner = f'''        <div className="work-list">
          <div className="section-head"><p className="eyebrow">{eyebrow}</p><h2 className="t-h2">{title}</h2></div>
            <ol className="work-index">
              {{ITEMS.map((it, i) => (
                <li key={{it.name}}>
                  <button type="button" onClick={{() => setShown(i)}} className={{i === shown ? "work-name is-active" : "work-name"}} aria-pressed={{i === shown}}
                    data-swarm-id={{`work-name-${{i + 1}}`}} data-swarm-role="button"
                    onMouseEnter={{() => setShown(i)}} onFocus={{() => setShown(i)}}>{{it.name}}</button>
                </li>
              ))}}
            </ol>
          <figure className="work-view" aria-live="polite">
            <Art key={{shown}} label={{ITEMS[shown].name}} src={{ITEMS[shown].image}} ratio="4 / 3" tone={{shown + 3}} sizes="(min-width: 1024px) 58vw, 100vw" />
            <figcaption className="work-meta">
              <span className="t-body muted">{{ITEMS[shown].note}}</span>
              {{detail(ITEMS[shown].name)
                ? <a href={{detail(ITEMS[shown].name)}} className="link-arrow" data-swarm-id="work-open" data-swarm-role="link">Xem chi tiết<span className="sr-only"> {{ITEMS[shown].name}}</span> <span aria-hidden>→</span></a>
                : <button type="button" className="btn btn-ghost" data-swarm-id="work-open" data-swarm-role="button" onClick={{() => openOrder(ITEMS[shown].name)}}>{{ORDER.title}}<span className="sr-only"> {{ITEMS[shown].name}}</span></button>}}
            </figcaption>
          </figure>
        </div>'''
    return _component(s, _root(s, "s-work", inner), client=True, prelude=f"\nconst ITEMS = {_js(items)};\n",
                      body="  const [shown, setShown] = useState(0);\n")



def _price_plans(s: Section, c: PageCopy) -> str:
    """The offer's plans or services with their prices, side by side (agents/page_needs.py adds it when the page has
    prices nobody would otherwise see). Cards stretch to one height and every button sits on the bottom edge, so a
    longer note never lifts one button above its neighbours."""
    plans = [{"name": i.name, "price": i.price, "note": i.note, "tag": i.tag} for i in c.items if i.price][:4]
    en = c.lang == "en"
    inner = f'''        <div className="section-head"><p className="eyebrow">{"Pricing" if en else "Bảng giá"}</p><h2 className="t-h2">{{{_js("Plans and prices" if en else f"Giá của {c.brand}", "pricing_title")}}}</h2></div>
        <ol className="price-plans">
          {{PLANS.map((p, i) => (
            <li key={{p.name}} className={{p.tag ? "price-plan is-featured" : "price-plan"}}>
              <div className="price-plan-head"><h3 className="t-h4">{{p.name}}</h3>{{p.tag && <span className="pill">{{p.tag}}</span>}}</div>
              <p className="price-plan-price t-num">{{p.price.split("/")[0]}}{{p.price.includes("/") && <span className="t-body muted">/{{p.price.split("/").slice(1).join("/")}}</span>}}</p>
              <p className="t-body muted">{{p.note}}</p>
              <button type="button" onClick={{() => openOrder(p.name)}} className={{p.tag ? "btn btn-primary" : "btn btn-ghost"}}
                data-swarm-id={{`plan-choose-${{i + 1}}`}} data-swarm-role="button">{{ORDER.title}}<span className="sr-only"> {{p.name}}</span></button>
            </li>
          ))}}
        </ol>'''
    return _component(s, _root(s, "s-pricing", inner), client=True, prelude=f"\nconst PLANS = {_js(plans)};\n")


CREATIVE_CSS = """
/* hero lead in two tones; the brand's name drawn very large in the footer (shown by studio-minimal) */
.lead-key { color: var(--text-primary); }
.footer-word { display: none; overflow: hidden; margin-top: 48px; container-type: inline-size; }
.footer-word::before { content: attr(data-word); display: block; font-family: var(--font-heading); font-size: var(--word-size, 12cqi); font-weight: 600;
  line-height: 0.85; letter-spacing: -0.05em; white-space: nowrap; color: var(--text-primary); }
/* pricing: equal-height cards, the button on the bottom edge of each */
.price-plans { display: grid; gap: var(--grid-gap); grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); margin: 0; padding: 0; list-style: none; }
.price-plan { display: flex; flex-direction: column; gap: 12px; padding: 24px; border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg); background: var(--bg-elevated); }
.price-plan.is-featured { border-color: var(--accent); }
.price-plan-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 32px; }
.price-plan > .btn { margin-top: auto; }
/* the amount large, the period ("/tháng") small beside it: a quarter column holds "199.000₫/tháng" on one line */
.price-plan-price { font-family: var(--font-heading); font-size: var(--text-h3); font-weight: 600; line-height: 1.2; overflow-wrap: anywhere; }
.price-plan-price .t-body { font-family: var(--font-body); font-weight: 400; }
/* phone: title, the photo, then the names; desktop: title and names on the left, the photo beside them */
.work-list { display: grid; gap: 24px; grid-template-areas: "head" "view" "names"; }
.work-list > .section-head { grid-area: head; }
.work-index { grid-area: names; display: flex; flex-direction: column; margin: 0; padding: 0; list-style: none; }
.work-view { grid-area: view; }
.work-name { min-height: 48px; padding: 0; border: 0; background: none; text-align: left; cursor: pointer;
  font-family: var(--font-heading); font-size: var(--text-h3); font-weight: 600; line-height: 1.2; letter-spacing: -0.02em;
  color: var(--text-secondary); transition: color var(--duration) var(--ease); }
.work-name:hover, .work-name.is-active { color: var(--text-primary); }
.work-name:hover { text-decoration: underline; text-decoration-thickness: 2px; text-underline-offset: 6px; }  /* the shown one too */
.work-view { display: flex; flex-direction: column; gap: 16px; margin: 0; }
.work-view .art { aspect-ratio: 4 / 3; }
.work-meta { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; }
@media (min-width: 1024px) { .work-list { grid-template-columns: 5fr 7fr; grid-template-rows: auto 1fr; grid-template-areas: "head view" "names view";
    align-items: start; column-gap: 64px; }
  .work-view { position: sticky; top: 96px; } }
"""

RENDERERS = {
    "hero-overlay": _hero_overlay, "hero-editorial": _hero_editorial, "hero-centered": _hero_centered,
    "usp-strip": _usp, "picker-recommend": _picker, "title-with-count": _title_count, "inline-controls": _load_more,
    "work-list": _work_list, "price-plans": _price_plans,
}
_nx.BY_STRUCTURE.update(RENDERERS)
_nx.BY_ID["product-main"] = _pdp_main
_nx.BASE_CSS += CREATIVE_CSS


# ------------------------------------------------------------------ Creative touches on shared templates
# The shared templates (nextjs.py) stay as Clone needs them. A Creative page (`c.mark`) gets these on top, by
# wrapping the shared renderer and editing its output: Clone output never changes.

_LEAD = re.compile(r'<p className="t-lead">\{([^<]*?)\}</p>')


def _with_lead(render):
    """Hero lead in two tones (`_lead`) on the shared split hero."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        if not c.mark:
            return out
        return _LEAD.sub(lambda m: '<p className="t-lead">{((t: string) => { const i = t.search(/[,.;:]\\s/); '
                         'return i >= 16 && t.length - i > 16 ? <><span className="lead-key">{t.slice(0, i + 1)}</span>'
                         '{t.slice(i + 1)}</> : t; })(' + m.group(1) + ')}</p>', out, count=1)
    return wrapped


def _with_footer_word(render):
    """The brand's name very large across the bottom of the footer, drawn by CSS (no text node: QA's type-size
    count and screen readers skip it); hidden unless the layout style shows it (layouts.py, studio-minimal).
    Sized to the footer's own width (cqi): about 0.5em per character fills ~90% of it."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        mark = 'className="t-caption muted footer-bottom"'
        if not c.mark or mark not in out:
            return out
        size = max(6, min(24, round(180 / max(len(c.brand), 1))))
        word = (f'\n        <div className="footer-word" aria-hidden="true" data-word={{{json.dumps(c.brand, ensure_ascii=False)}}}'
                f' style={{{{ "--word-size": "{size}cqi" }} as React.CSSProperties}} />')
        at = out.index("</p>", out.index(mark)) + len("</p>")
        return out[:at] + word + out[at:]
    return wrapped


def _with_worded_figures(render):
    """A worded value ("Trên điện thoại") among numbers: the list is marked `is-words` and the layout sets the
    whole row one size smaller (layouts.WORDED_FIGURES), so it stays level."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        if c.mark and any(len(v) > 10 or not re.search(r"\d", v) for v, _ in c.facts):
            out = out.replace('<dl className="metrics">', '<dl className="metrics is-words">', 1)
        return out
    return wrapped


def screen_props(c: PageCopy, every: bool = False) -> list[dict]:
    """One app screen per story row (software packs): the row about stock shows the stock screen, and so on."""
    from chromaswarm.developer.app_pages import preview_props
    from chromaswarm.developer.industry import RULES
    rows = [tuple(r) for r in c.preview_rows]
    # the pack whose app window this page shows (a copywriter's own records have no matching screens: one window)
    pack = next((p for _, p, _ in RULES if p.get("preview") and [tuple(r) for r in p["preview"]["rows"]] == rows), {})
    base = preview_props(c)
    return [{**base, "title": sc["title"], "on": min(int(sc.get("on", 0)), len(base["nav"]) - 1),
             "figures": [list(f) for f in sc["figures"]],
             "rows": [{"name": n, "meta": m, "status": st} for n, m, st in sc["rows"]],
             **({"_words": _fold(" ".join([sc["title"], *sc.get("words", [])]))} if every else {})}
            for sc in pack.get("screens", [])]


def _with_screens(render):
    """Software rows: each shows its own screen (orders, then stock, then the report), not one window three times."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        one = "<ProductPreview {...PREVIEW} title={title} />"
        if not (c.mark and c.preview_rows and one in out):
            return out
        found = screen_props(c)[:3]
        if not found:
            return out
        screens = _js(found, "screens")
        out = out.replace(one, "<ProductPreview {...(SCREENS[i] ?? { ...PREVIEW, title })} />", 1)
        at = out.index("\n", out.index("const PREVIEW = ")) + 1
        return out[:at] + f"const SCREENS: (typeof PREVIEW & {{ on?: number }})[] = {screens};\n" + out[at:]
    return wrapped


def _fold(text: str) -> set[str]:
    import unicodedata
    plain = unicodedata.normalize("NFD", text.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z0-9]+", plain) if len(w) >= 2 and w not in {"hang", "cua", "cho", "the", "and", "va", "mot", "cac"}}


def feature_screens(c: PageCopy, names: list[str]) -> list[dict]:
    """Software without a real screenshot: each listed feature shows the product's own screen, titled by the feature,
    the menu item it lives under lit, and that screen's records when the pack has one (else the overview's).
    Never a stock photo standing in for an interface."""
    from chromaswarm.developer.app_pages import preview_props
    base = preview_props(c)
    screens = screen_props(c, every=True)
    # A screen the page already shows whole (the story rows take the first ones, the hero the overview) is not
    # drawn a second time: an unused screen about the feature comes first, else that screen as its list view.
    used = set(range(min(3, len(c.story)))) if c.story else set()
    out = []
    for name in names:
        words = _fold(name)
        # the pack's screens sharing words with the feature, most first; an unused one wins over a closer used one
        ranked = sorted((n for n, sc in enumerate(screens) if words & sc["_words"]),
                        key=lambda n: (n in used, -len(words & screens[n]["_words"])))
        if ranked:
            n = ranked[0]
            shown = {k: v for k, v in screens[n].items() if k != "_words"} | {"title": name}
            out.append(shown | {"view": "list"} if n in used else shown)
            used.add(n)
            continue
        on = next((n for n, item in enumerate(base["nav"]) if words & _fold(item)), 0)
        out.append({**base, "title": name, "on": on, "view": "list"})  # the hero already shows the overview whole
    return out


_ART_OF = re.compile(r'<Art (?:key=\{\w+\} )?label=\{(it|ITEMS\[(?:shown|active)\])\.name\} src=\{\1\.image\}[^>]*/>')


def _with_feature_screens(render):
    """Feature lists on a software page (work list, bento): the product's screens instead of stock photos."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        if not (c.mark and c.product_ui and _ART_OF.search(out) and "const ITEMS = " in out):
            return out
        names = [i.name for i in (c.cards or c.items)[:6]]
        screens = _js(feature_screens(c, names), "feature_screens")

        def swap(m: re.Match) -> str:
            ref = m.group(1)
            idx = "i" if ref == "it" else ref[len("ITEMS["):-1]
            key = " key={shown}" if idx == "shown" else ""  # the work list redraws the shown screen
            return f"<ProductPreview{key} {{...FEATURES_SHOWN[{idx}]}} />"
        out = _ART_OF.sub(swap, out)
        at = out.index("\n", out.index("const ITEMS = ")) + 1
        out = out[:at] + f"const FEATURES_SHOWN: React.ComponentProps<typeof ProductPreview>[] = {screens};\n" + out[at:]
        if 'from "@/components/ProductPreview"' not in out:
            first = out.index("import ")
            out = out[:first] + 'import { ProductPreview } from "@/components/ProductPreview";\n' + out[first:]
        return out
    return wrapped


CATEGORY_ART = '<Art label={name} ratio="4 / 5" tone={i + 1} sizes="(min-width: 1024px) 25vw, 70vw" />'
CATEGORY_CSS = """
/* Category tiles without a photo of their own (creative_sections._with_category_photos): drawn mark + name */
.cat-tile { display: flex; flex-direction: column; justify-content: space-between; gap: 24px; min-height: 176px; padding: 24px;
  border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); background: var(--bg-elevated);
  transition: border-color var(--duration) var(--ease); }
.cat-tile:hover { border-color: var(--border-strong); }
/* the closing band's line of facts is reading text: a readable measure, not the band's whole width */
/* the footer's last line (© + photo credits) reads at a readable measure; its rule still spans the footer */
.footer-bottom { padding-right: max(0px, calc(100% - 34em)); }
.band-note { max-width: 32em; }  /* ~65-75 characters in any of the preset fonts (65ch is ~92 in Geist: its "0" is wide) */
"""


def category_photos(cats: list[str], free: list[str]) -> list[str]:
    """A spare photo per category showing what the category's name says ("Chân dung" → a portrait), each once;
    photos that are only scenes of the trade (not labelled, e.g. spa) fit any category. [] when one category has
    none: the whole row is then drawn (a family photo under "Chân dung" is worse than a drawn mark)."""
    from chromaswarm.developer.photos import SUBJECTS, _find
    from chromaswarm.agents.consultant import fold
    pid = lambda u: u.split("?")[0].rsplit("/", 1)[-1]
    if len(free) < len(cats):
        return []
    if not any(pid(u) in SUBJECTS for u in free):
        return free[:len(cats)]
    out, used = [], set()
    for cat in cats:
        low, folded = cat.lower(), fold(cat)
        hit = next((u for u in free if u not in used
                    and any(_find(w, low, folded) for w in SUBJECTS.get(pid(u), []) if w != "*")), None)
        if not hit:
            return []
        out.append(hit)
        used.add(hit)
    return out


def category_icons(cats: list[str]) -> list[str]:
    """One drawing per category, of what it holds ("Bánh kem" → cake); a category whose words name nothing, or whose
    drawing a tile before already took, gets the next meaning-free one (never the same drawing twice in the row)."""
    from chromaswarm.developer.icons import mark_for
    out: list[str] = []
    for cat in cats:
        icon = mark_for(cat)
        if not icon or icon in out:
            icon = next(k for k in ("box", "tag", "check", "shield", "people", "clock") if k not in out)
        out.append(icon)
    return out


def _with_category_photos(render):
    """Category tiles never borrow a product card's photo (the cards below would show the same picture twice):
    each takes a photo no card, hero or story row shows; when there are not enough, every tile is the
    category's drawn icon and name (as the story rows become numbered points without spare photos)."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        if not (c.mark and c.categories and CATEGORY_ART in out):
            return out
        free = (c.spare_images or [])[min(3, len(c.story)):]  # the story rows take the first spare photos
        cats = c.categories
        at = out.index("\n", out.index("const CATS = ")) + 1
        pics = category_photos(cats, free)
        if pics:
            out = out.replace(CATEGORY_ART, CATEGORY_ART.replace("<Art label={name}", "<Art label={name} src={CAT_PICS[i]}"), 1)
            return out[:at] + f"const CAT_PICS: string[] = {json.dumps(pics)};\n" + out[at:]
        out = out.replace(CATEGORY_ART, '<span className="icon-chip" aria-hidden><Icon name={CAT_ICONS[i]} /></span>', 1)
        out = out.replace('className="product scroller-item"', 'className="product scroller-item cat-tile"', 1)
        out = out[:at] + f"const CAT_ICONS = {json.dumps(category_icons(cats))};\n" + out[at:]
        if "<Art" not in out:
            out = out.replace('import { Art } from "@/components/Art";\n', "", 1)
        if 'from "@/components/Icon"' not in out:
            first = out.index("import ")
            out = out[:first] + 'import { Icon } from "@/components/Icon";\n' + out[first:]
        return out
    return wrapped


_nx.BASE_CSS += CATEGORY_CSS
_nx.BY_STRUCTURE["horizontal-scroller"] = _with_category_photos(_nx.BY_STRUCTURE["horizontal-scroller"])
_nx.BY_STRUCTURE["work-list"] = _with_feature_screens(_nx.BY_STRUCTURE["work-list"])
_nx.BY_STRUCTURE["bento"] = _with_feature_screens(_nx.BY_STRUCTURE["bento"])
_nx.BY_STRUCTURE["split-7-5"] = _with_lead(_nx.BY_STRUCTURE["split-7-5"])
_nx.BY_ID["site-footer"] = _with_footer_word(_nx.BY_ID["site-footer"])
_nx.BY_STRUCTURE["inline-metrics"] = _with_worded_figures(_nx.BY_STRUCTURE["inline-metrics"])
_nx.BY_STRUCTURE["alternating-z"] = _with_screens(_nx.BY_STRUCTURE["alternating-z"])


def _with_card_h2(render):
    """The catalog's grid follows the page's h1 directly (no h2 between): its cards' names are h2, never a
    skipped level (h1 → h3). Same look: the class keeps the size."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        if not c.mark:
            return out
        return out.replace('<h3 className="t-h4">', '<h2 className="t-h4">').replace("</h3>", "</h2>")
    return wrapped


_nx.BY_STRUCTURE["sidebar-grid-4"] = _with_card_h2(_nx.BY_STRUCTURE["sidebar-grid-4"])


def _with_fresh_gallery(render):
    """The gallery's tiles take the photos after the ones the hero and the story rows already show (they all index
    the page's one photo list by tone): a project page never shows a photo twice."""
    def wrapped(s: Section, c: PageCopy) -> str:
        out = render(s, c)
        if not c.mark:
            return out
        used = 1 + min(len(c.story), 3)
        return out.replace("tone={i} />", f"tone={{i + {used}}} />", 1)
    return wrapped


_nx.BY_STRUCTURE["gallery"] = _with_fresh_gallery(_nx.BY_STRUCTURE["gallery"])
# The app window can light any menu item (`on`, default 0 = as before), so a row's screen marks its own item.
_nx.PRODUCT_PREVIEW_TSX = _nx.PRODUCT_PREVIEW_TSX.replace("label: string };", "label: string; on?: number };", 1).replace(
    "rows, label }: Props)", "rows, label, on = 0 }: Props)", 1).replace('i === 0 ? "is-on"', 'i === on ? "is-on"', 1)
# `view="list"`: the same screen as its records only (no figures, no chart), for a feature whose screen the page
# already shows whole: the page never draws one picture twice.
_nx.PRODUCT_PREVIEW_TSX = _nx.PRODUCT_PREVIEW_TSX.replace("on?: number };", 'on?: number; view?: "list" };', 1).replace(
    "on = 0 }: Props)", "on = 0, view }: Props)", 1).replace(
    '          <div className="pp-figs">', '          {view !== "list" && <>\n          <div className="pp-figs">', 1).replace(
    "          </svg>\n", "          </svg>\n          </>}\n", 1).replace(
    '<div className="pp" role="img"', '<div className="pp" data-view={view} role="img"', 1)
