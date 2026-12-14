"""Compositions of the 41 layout styles (agents/layout_library.py): one stylesheet per style, written to
`app/layout.css` between surface.css and heal.css, so B11 heal rules still win.

The templates' markup stays the same; a style re-composes it. Rules every block keeps, checked by Master QA:
colours and radii are tokens, spacing is on the 8pt scale, type sizes come from the type scale, columns and
side rails exist only from 1024px (phones stay one column), page gutters are never removed, controls keep
their own states and borders.
"""

from __future__ import annotations

import re

D = "@media (min-width: 1024px)"

# ---------------------------------------------------------------- moves shared by several styles

RAIL = f"""/* side rail: the header becomes a fixed column on desktop */
{D} {{
  body {{ padding-left: 256px; }}
  .s-nav, .s-nav.s-nav-shop {{ position: fixed; inset: 0 auto 0 0; width: 256px; margin: 0; border: 0; border-right: 1px solid var(--border-subtle);
    border-radius: 0; background: var(--rail-bg, var(--bg-surface)); -webkit-backdrop-filter: none; backdrop-filter: none; overflow-y: auto; }}
  .nav-row {{ flex-direction: column; flex-wrap: nowrap; align-items: stretch; justify-content: flex-start; gap: 24px; min-height: 100%;
    padding: 32px 24px; }}
  .nav-logo, .s-nav-shop .nav-logo {{ white-space: normal; overflow: visible; line-height: 1.2; }}
  .nav-links, .nav-links.is-open {{ flex-direction: column; align-items: stretch; gap: 4px; }}
  .nav-link {{ padding-inline: 12px; border-radius: var(--radius-sm); }}
  .nav-link:hover {{ background: var(--bg-elevated); }}
  .nav-actions {{ margin: auto 0 0; flex-wrap: wrap; }}
  .cart-pop {{ position: fixed; right: auto; left: 24px; bottom: 96px; top: auto; }}
  .nav-search {{ width: 100%; }}
  .s-hero-overlay {{ min-height: 88vh; }}
}}
"""

TILES = """/* content blocks as bordered panels */
.metrics { gap: 16px; padding-block: 0; border: 0; }
.metric { padding: 24px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); background: var(--bg-elevated); }
.bento { gap: 16px; }
.bento .product, .grid-4 .product { padding: 16px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); background: var(--bg-elevated); }
"""

STORY_TILES = f"""/* story rows side by side as panels: photo on top, words under it */
{D} {{
  .z-rows {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; align-items: stretch; }}
  .z-rows > .split {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 24px; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ aspect-ratio: 4 / 3 !important; }}
  .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }}
  .z-rows .t-lead {{ font-size: var(--text-body); }}
}}
.z-rows {{ gap: 24px; }}
"""

COMPACT = """/* tighter chapters: half the section rhythm */
.s { padding-block: calc(var(--section-y) / 2); }
.z-rows { gap: calc(var(--section-y) / 2); }
"""

# Cards are tap targets: 8px apart (QA), drawn as joined cells. Each cell rings itself with 4px of the page and a line;
# a later cell's ring covers its neighbour's line, so exactly one line shows between two cells.
HAIRLINE_GRID = f"""/* joined cells: 1px lines between them, one frame around */
.bento, .grid-4 {{ gap: 8px; padding: 4px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); overflow: hidden; }}
.bento .product, .grid-4 .product {{ padding: 24px; background: var(--bg-primary); box-shadow: 0 0 0 4px var(--bg-primary), 0 0 0 5px var(--border-subtle); }}
.metrics {{ gap: 1px; padding: 0; background: var(--border-subtle); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); overflow: hidden; }}
.metric {{ padding: 24px; background: var(--bg-primary); }}
"""

HEAD_LEFT = f"""/* section head in a narrow left column, content in the wide one */
{D} {{
  .s-bento > .container, .s-grid > .container, .s-scroller > .container {{ display: grid; grid-template-columns: 3fr 9fr; column-gap: var(--grid-gap); align-items: start; }}
  .s-bento > .container > *, .s-grid > .container > *, .s-scroller > .container > * {{ grid-column: 2; }}
  .s-bento > .container > .section-head, .s-grid > .container > .row, .s-scroller > .container > .section-head {{ grid-column: 1; grid-row: 2 / span 4; }}
  .s-bento .bento, .s-grid .grid-4, .s-scroller .scroller {{ margin-top: 0; }}
  .s-grid .grid-4 {{ grid-template-columns: repeat(3, 1fr); }}
  .s-faq .split {{ grid-template-columns: 3fr 9fr; }}
}}
"""

LEAD_TILE = f"""{D} {{
  .bento {{ grid-template-columns: repeat(4, 1fr); grid-auto-flow: dense; }}
  .bento > :first-child {{ grid-column: span 2; grid-row: span 2; }}
  .bento > :first-child .art {{ height: auto; min-height: 320px; flex: 1; }}
  .bento > .bento-wide:not(:first-child) {{ grid-column: span 2; }}
  .bento > :not(.bento-wide) {{ grid-column: span 1; }}
  .bento .product:not(:first-child) .art {{ height: 208px; }}
}}
"""

SQUARE = ".art, .hero-editorial > .art, .card, .hero-panel, .modal, .metric, .pp, .bento, .grid-4, .metrics, .bento .product, .grid-4 .product { border-radius: 0; }\n"
RULED_INSET = """/* a strong rule opens every chapter, inside the page gutters */
.s-metrics > .container::before, .s-z > .container::before, .s-bento > .container::before, .s-grid > .container::before,
.s-faq > .container::before, .s-scroller > .container::before { content: ""; display: block; grid-column: 1 / -1 !important;
  height: 2px; margin-bottom: 24px; background: var(--text-primary); }
.s-metrics .metrics { border: 0; padding-block: 0; }
"""

# The product's own interface (ProductPreview) in a narrow column: its sidebar gives way to the content.
PREVIEW_FIT = """.pp { container-type: inline-size; }
@container (max-width: 440px) { .pp-body { grid-template-columns: minmax(0, 1fr); min-height: 0; } .pp-side, .pp-row small { display: none; }
  .pp-row { grid-template-columns: minmax(0, 1fr) auto; } .pp-main { padding: 16px; } }
"""

CSS: dict[str, str] = {}

CSS["saas-dashboard"] = RAIL + TILES + STORY_TILES + COMPACT + f"""
{D} {{ .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); }} .s-hero .split {{ grid-template-columns: 1fr 1fr; }} .t-display {{ font-size: var(--text-h1); line-height: 1.1; }} }}
.z-rows > .split, .z-item {{ padding: 24px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); background: var(--bg-elevated); }}
.bento .art {{ height: 208px; }}
"""

CSS["bento-grid"] = TILES + LEAD_TILE + f"""
.metric, .bento .product, .grid-4 .product, .z-rows > .split, .z-item {{ border: 0; background: var(--bg-surface); }}
.s-alt .metric, .s-alt .bento .product, .s-alt .grid-4 .product, .s-alt .z-rows > .split, .s-alt .z-item {{ background: var(--bg-elevated); }}
.z-rows {{ gap: 16px; }}
.z-rows > .split, .z-item {{ padding: 24px; border-radius: var(--radius-lg); }}
{D} {{
  .z-rows {{ display: grid; grid-template-columns: repeat(6, 1fr); }}
  .z-rows > .split {{ grid-column: span 3; grid-template-columns: minmax(0, 1fr); align-content: start; gap: 24px; }}
  .z-rows > .split:first-child {{ grid-column: 1 / -1; grid-template-columns: 7fr 5fr; align-items: center; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows > .split:not(:first-child) .art {{ aspect-ratio: 16 / 9 !important; }}
  .z-rows > .split:not(:first-child) .t-h2 {{ font-size: var(--text-h3); }}
  .metrics {{ grid-template-columns: 2fr 1fr 1fr 1fr; }}
  .metric:only-child {{ grid-column: 1 / -1; }}
}}
"""

CSS["split-screen"] = f"""
{D} {{
  .s-hero {{ padding-block: 0; }}
  .s-hero > .container {{ max-width: none; padding-inline: 0; }}
  .s-hero .split {{ grid-template-columns: 1fr 1fr; gap: 0; min-height: min(80vh, 800px); align-items: stretch; }}
  .s-hero .split > .stack {{ justify-content: center; padding: 64px clamp(32px, 6vw, 96px) 64px max(var(--gutter), calc((100vw - var(--container-max)) / 2 + var(--gutter))); }}
  .s-hero .split > .art {{ height: 100%; aspect-ratio: auto !important; border-radius: 0; }}
  .s-hero .split > .pp {{ align-self: center; width: auto; margin: 32px; }}
  .s-z {{ padding-block: 0; }}
  .s-z > .container:has(.z-rows) {{ max-width: none; padding-inline: 0; }}
  .z-rows {{ gap: 0; }}
  .z-rows > .split {{ grid-template-columns: 1fr 1fr; gap: 0; align-items: stretch; min-height: 480px; }}
  .z-rows > .split > .stack {{ justify-content: center; padding: 64px clamp(32px, 6vw, 96px); }}
  .z-rows .art {{ height: 480px; aspect-ratio: auto !important; border-radius: 0; }}
  .z-rows .pp {{ align-self: center; width: auto; margin: 32px; }}
  .s-z > .container:has(.z-list) {{ padding-block: var(--section-y); }}
  .s-faq .split, .band {{ grid-template-columns: 1fr 1fr; }}
  .bento {{ grid-template-columns: 1fr 1fr; }} .bento-wide {{ grid-column: auto; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
}}
"""

CSS["card-based"] = TILES + STORY_TILES + f"""
.z-rows > .split, .z-item {{ padding: 24px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); background: var(--bg-elevated); }}
.faq {{ gap: 16px; border: 0; }}
.faq-item {{ padding-inline: 24px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); background: var(--bg-elevated); }}
.bento {{ gap: 24px; }}
.bento .product > .btn-link {{ margin-top: auto; }}
.bento .art {{ height: 224px; }}
{D} {{ .bento {{ grid-template-columns: repeat(4, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento:has(> :nth-child(3):last-child) {{ grid-template-columns: repeat(3, 1fr); }}
  .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .bento .product-meta {{ flex-direction: column; gap: 8px; align-items: flex-start; }} }}
"""

CSS["floating-panels"] = f"""
body {{ background: var(--bg-surface); }}
.s-nav {{ top: 12px; margin: 12px var(--gutter) 0; border: 0; border-radius: var(--radius-lg); background: var(--bg-elevated); box-shadow: var(--shadow-md); }}
@media (max-width: 767px) {{ .nav-links.is-open {{ inset: 72px 0 auto 0; border-radius: var(--radius-lg); }} }}
main > .s, .s {{ margin: 16px var(--gutter) 0; border-radius: var(--radius-lg); background: var(--bg-elevated); box-shadow: var(--shadow-sm); padding-block: calc(var(--section-y) * 0.75); }}
.s.s-alt {{ background: var(--bg-primary); }}
.s.s-band {{ background: var(--text-primary); }}
.s.s-footer {{ border: 0; margin-bottom: 16px; }}
.s-metrics .metrics {{ border: 0; padding-block: 0; }}
.hero-panel {{ background: var(--bg-surface); }}
.s-hero-overlay {{ margin: 16px var(--gutter) 0; border-radius: var(--radius-lg); }}
"""

CSS["swiss-grid"] = HEAD_LEFT + SQUARE + RULED_INSET + f"""
.bento {{ gap: 32px 24px; }}
{D} {{
  .t-display {{ max-width: 14ch; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 3fr 9fr; align-items: start; }}
  .z-rows > .split > .art, .z-rows > .split > .pp {{ order: 2; }} .z-rows > .split.is-flipped > :first-child {{ order: 2; }}
  .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
  .z-rows .art {{ aspect-ratio: 16 / 9 !important; }}
  .s-bento .bento {{ grid-template-columns: repeat(3, 1fr); }} .bento-wide {{ grid-column: auto; }}
  .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .bento > :nth-child(4):last-child {{ grid-column: 1 / -1; }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); }}
  .band {{ grid-template-columns: 9fr 3fr; }}
}}
.s-alt {{ background: var(--bg-primary); }}
.metric dt {{ font-size: var(--text-h2); line-height: 1.1; }}
"""

CSS["editorial"] = f"""
.art, .hero-editorial > .art {{ border-radius: 0; }}
.t-display {{ line-height: 1.05; }}
.s-alt {{ background: var(--bg-primary); }}
.s-metrics .metrics {{ border-block: 1px solid var(--text-primary); }}
{D} {{
  .t-display-wide {{ max-width: 20ch; }}
  .hero-editorial > .art {{ margin-top: 32px; border-radius: 0; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr; gap: 32px; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ aspect-ratio: 21 / 9 !important; border-radius: 0; }}
  .z-rows > .split > .stack {{ display: grid; grid-template-columns: 5fr 7fr; column-gap: 64px; align-items: start; }}
  .z-rows > .split > .stack > .t-lead {{ max-width: 52ch; }}
  .bento {{ grid-template-columns: 7fr 5fr; gap: 64px 48px; }} .bento-wide {{ grid-column: auto; }}
  .bento .art {{ height: 400px; border-radius: 0; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .s-faq .split {{ grid-template-columns: 4fr 8fr; }}
}}
"""

CSS["asymmetric"] = f"""
{D} {{
  .s-hero .split {{ grid-template-columns: 8fr 4fr; align-items: end; }}
  .z-rows > .split {{ grid-template-columns: 8fr 4fr; }}
  .z-rows > .split.is-flipped {{ grid-template-columns: 4fr 7fr; padding-left: 96px; }}
  .z-rows > .split.is-flipped > .stack {{ grid-column: 1; grid-row: 1; }}
  .z-rows > .split.is-flipped > :first-child {{ grid-column: 2; grid-row: 1; }}
  .bento {{ grid-template-columns: 7fr 5fr; gap: 48px; align-items: start; }} .bento-wide {{ grid-column: auto; }}
  .bento > :nth-child(even) {{ margin-top: 96px; }}
  .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .bento > :nth-child(odd) .art {{ height: 480px; }} .bento > :nth-child(even) .art {{ height: 320px; }}
  .s-bento .section-head {{ padding-left: 96px; }}
  .metrics {{ margin-left: 96px; }}
  .s-faq .split {{ grid-template-columns: 4fr 8fr; }}
}}
"""

CSS["monochrome"] = """
:root { --accent: var(--text-primary); --accent-hover: var(--text-secondary); --accent-fg: var(--bg-primary); --accent-ink: var(--text-primary);
  --action: var(--text-primary); --action-hover: var(--text-secondary); --action-fg: var(--bg-primary); --action-ink: var(--text-primary);
  --band-action: var(--bg-primary); --band-action-fg: var(--text-primary); }
img.art { filter: grayscale(1); transition: filter var(--duration) var(--ease); }
.product:hover > img.art, .product:hover .product-media img.art { filter: grayscale(0); }
.art, .hero-editorial > .art { border-radius: 0; }
.t-display, .t-h1, .t-h2 { letter-spacing: -0.04em; }
.s-metrics .metrics { border-block: 2px solid var(--text-primary); }
.s-alt { background: var(--bg-primary); }
.faq { border-top: 2px solid var(--text-primary); }
@media (min-width: 1024px) { .bento { grid-template-columns: repeat(2, 1fr); gap: 48px 24px; } .bento-wide { grid-column: auto; } .bento .art { height: 400px; }
  .bento > :nth-child(3):last-child { grid-column: 1 / -1; }
  .z-rows > .split, .z-rows > .split.is-flipped { grid-template-columns: 1fr 1fr; } }
"""

CSS["typography-first"] = RULED_INSET + f"""
.hero-text {{ max-width: none; gap: 32px; }}
.hero-text .t-h1 {{ font-size: clamp(2.75rem, 8vw, 7rem); line-height: 1; letter-spacing: -0.04em; max-width: 14ch; }}
.s-alt {{ background: var(--bg-primary); }}
.z-rows {{ gap: 0; }}
.z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); padding-block: 32px; border-bottom: 1px solid var(--border-strong); }}
.z-rows > .split > .art, .z-rows > .split > .pp {{ display: none; }}
.z-rows .t-h2 {{ font-size: var(--text-h1); line-height: 1.1; }}
.z-list {{ gap: 0; }}
.z-item {{ padding-block: 32px; }}
.z-item .t-h3 {{ font-size: var(--text-h1); line-height: 1.1; }}
.metric dt {{ font-size: var(--text-h1); line-height: 1.1; }}
{D} {{
  .z-rows > .split > .stack {{ display: grid; grid-template-columns: 8fr 4fr; column-gap: 64px; align-items: end; }}
  .z-list {{ grid-template-columns: 1fr; }}
  .z-item {{ display: grid; grid-template-columns: 1fr 7fr 4fr; column-gap: 32px; align-items: baseline; }}
  .bento {{ grid-template-columns: repeat(4, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento .art {{ height: 208px; }}
  .bento:has(> :nth-child(3):last-child) {{ grid-template-columns: repeat(3, 1fr); }} .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .bento .product-meta {{ flex-direction: column; gap: 8px; align-items: flex-start; }}
  .band .t-h2 {{ font-size: var(--text-h1); line-height: 1.1; max-width: 18ch; }}
}}
"""

CSS["parallax"] = f"""
.s-hero-overlay {{ min-height: 100svh; }}
.s-hero-overlay > .art {{ height: 112%; top: -6%; }}
{D} {{
  .z-rows {{ gap: var(--section-y); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 8fr 4fr; align-items: center; }}
  .z-rows > .split.is-flipped {{ grid-template-columns: 4fr 8fr; }}
  .z-rows .art {{ aspect-ratio: 4 / 3 !important; min-height: 520px; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento .art {{ height: 480px; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
}}
"""

CSS["glassmorphism"] = f"""
.s-alt {{ background: transparent; }}
.metrics {{ background: var(--bg-elevated); background: color-mix(in srgb, var(--bg-elevated) 80%, transparent); }}
.bento .product, .z-rows > .split, .z-item {{ padding: 24px; border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent); border-radius: var(--radius-lg);
  background: color-mix(in srgb, var(--bg-elevated) 80%, transparent); -webkit-backdrop-filter: blur(24px); backdrop-filter: blur(24px); }}
.bento {{ gap: 24px; }}
.z-rows {{ gap: 24px; }}
{D} {{ .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .s-hero-overlay {{ min-height: 88vh; }} }}
"""

CSS["neumorphism"] = f"""
:root {{ --soft-dark: color-mix(in srgb, var(--text-primary) 9%, transparent); --soft-light: var(--bg-elevated); }}
body, .s-nav {{ background: var(--bg-surface); }}
.s-alt {{ background: var(--bg-surface); }}
.hero-panel, .bento .product, .metric, .faq-item, .z-item, .grid-4 .product, .card {{ border: 0; border-radius: var(--radius-lg); background: var(--bg-surface);
  box-shadow: 8px 8px 24px var(--soft-dark), -4px -4px 8px var(--soft-light); }}
.bento .product, .metric, .z-item, .grid-4 .product {{ padding: 24px; }}
.metrics {{ gap: 24px; padding-block: 0; border: 0; }}
.bento {{ gap: 32px; }}
.faq {{ gap: 16px; border: 0; }}
.faq-item {{ padding-inline: 24px; }}
.btn-ghost, .input, .filter, .tab, .icon-btn {{ border: 1px solid var(--border-strong); }}
{D} {{ .metrics {{ grid-template-columns: repeat(4, 1fr); }} .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }} }}
"""

CSS["horizontal-scroll"] = f"""
.bento, .grid-4, .z-rows {{ display: grid; grid-auto-flow: column; grid-template-columns: none; grid-auto-columns: min(80vw, 320px); gap: 24px; overflow-x: auto;
  scroll-snap-type: x mandatory; padding-bottom: 16px; position: relative; }}
.bento > *, .grid-4 > *, .z-rows > * {{ scroll-snap-align: start; }}
.bento-wide {{ grid-column: auto; }}
.z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 24px; }}
.z-rows > .split.is-flipped > :first-child {{ order: 0; }}
.z-rows .art {{ aspect-ratio: 4 / 3 !important; }}
.z-rows .t-h2 {{ font-size: var(--text-h3); line-height: 1.3; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
{D} {{ .bento {{ grid-auto-columns: 440px; grid-template-columns: none; }} .bento .art {{ height: 480px; }} .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .grid-4 {{ grid-auto-columns: 320px; grid-template-columns: none; }} .z-rows {{ grid-auto-columns: 520px; }} }}
@media (min-width: 768px) and (max-width: 1023px) {{ .bento, .grid-4 {{ grid-template-columns: none; grid-auto-columns: 360px; }} .bento > :nth-child(3):last-child {{ grid-column: auto; }} }}
"""

CSS["immersive-3d"] = f"""
.s-hero-centered {{ padding-block: var(--section-y); }}
{D} {{
  .hero-centered .t-display {{ max-width: 20ch; }}
  .hero-panel, .z-rows .art, .z-rows .pp, .bento .art {{ transition: transform 400ms var(--ease); }}
  .s-hero-centered .hero-centered, .z-rows > .split, .bento {{ perspective: 1200px; }}
  .hero-panel {{ transform: rotateX(8deg); transform-origin: center top; }}
  .hero-panel:hover {{ transform: none; }}
  .z-rows > .split > .art, .z-rows > .split > .pp {{ transform: rotateY(10deg); }}
  .z-rows > .split.is-flipped > .art, .z-rows > .split.is-flipped > .pp {{ transform: rotateY(-10deg); }}
  .z-rows > .split > .art:hover, .z-rows > .split > .pp:hover {{ transform: none; }}
  .bento .product:hover .art {{ transform: rotateX(4deg) scale(0.98); }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento .art {{ height: 400px; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
}}
@media (prefers-reduced-motion: reduce) {{ .hero-panel, .z-rows .art, .z-rows .pp {{ transform: none !important; }} }}
"""

CSS["notion-style"] = RAIL + COMPACT + f"""
.container {{ max-width: 880px; }}
.s-nav .container {{ max-width: none; }}
.s-alt {{ background: var(--bg-primary); }}
.t-h1 {{ letter-spacing: -0.02em; }}
.t-h2 {{ font-size: var(--text-h3); line-height: 1.3; }}
.z-rows {{ gap: 48px; }}
.z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); gap: 16px; }}
.z-rows > .split > .stack {{ order: -1; gap: 8px; }}
.z-rows .art {{ aspect-ratio: 16 / 9 !important; border-radius: var(--radius-sm); }}
.z-rows .t-lead {{ font-size: var(--text-body); }}
.bento, .grid-4 {{ gap: 16px; }}
.bento .product, .grid-4 .product {{ padding: 16px; border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); }}
.bento .art {{ height: 160px; border-radius: var(--radius-sm); }}
.metrics {{ gap: 16px; padding-block: 16px; }} .metric dt {{ font-size: var(--text-h4); }}
.s-band {{ background: var(--bg-surface); color: var(--text-primary); }}
.s-band .btn-inverse {{ background: var(--action); color: var(--action-fg); }} .s-band .link-arrow {{ color: var(--action-ink); }}
.band-note {{ color: var(--text-secondary); }}
{D} {{ .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .grid-4 {{ grid-template-columns: repeat(2, 1fr); }} .s-faq .split {{ grid-template-columns: minmax(0, 1fr); }}
  .band {{ grid-template-columns: minmax(0, 1fr); }} .z-list {{ grid-template-columns: minmax(0, 1fr); gap: 24px; }} }}
"""

CSS["linear-style"] = HAIRLINE_GRID + f"""
body {{ background: var(--bg-primary); }}
body::after {{ content: ""; position: absolute; inset: 0 0 auto 0; height: 640px; z-index: -1; pointer-events: none;
  background: radial-gradient(56rem 28rem at 30% 0%, color-mix(in srgb, var(--accent) 10%, transparent), transparent 70%); }}
.s-nav {{ background: color-mix(in srgb, var(--bg-primary) 90%, transparent); }}
.s-alt {{ background: transparent; }}
.s + .s:not(.s-band):not(.s-hero-overlay) {{ border-top: 1px solid var(--border-subtle); }}
.t-display, .t-h1, .t-h2 {{ letter-spacing: -0.035em; }}
.hero-editorial > .art {{ border: 1px solid var(--border-subtle); }}
.z-rows {{ gap: 1px; background: var(--border-subtle); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); overflow: hidden; }}
.z-rows > .split {{ padding: 24px; background: var(--bg-primary); }}
{D} {{
  .z-rows {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 24px; padding: 32px; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ aspect-ratio: 4 / 3 !important; }}
  .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; letter-spacing: -0.01em; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
}}
.s-band {{ background: var(--bg-surface); color: var(--text-primary); border-block: 1px solid var(--border-subtle); }}
.s-band .btn-inverse {{ background: var(--action); color: var(--action-fg); }} .s-band .link-arrow {{ color: var(--action-ink); }}
.band-note {{ color: var(--text-secondary); }}
"""

CSS["developer-console"] = TILES + STORY_TILES + COMPACT + f"""
.s-bento .t-h2::before, .s-faq .t-h2::before, .s-grid .t-h2::before {{ content: "> "; color: var(--action-ink); }}
.metric, .bento .product, .grid-4 .product, .z-rows > .split, .z-item {{ border-radius: var(--radius-sm); }}
.z-rows > .split, .z-item {{ padding: 24px; border: 1px solid var(--border-subtle); background: var(--bg-elevated); }}
.s-hero .split > .art, .hero-panel {{ border: 1px solid var(--border-strong); border-top: 32px solid var(--text-primary); border-radius: var(--radius-sm); }}
.bento .product, .grid-4 .product {{ padding: 0 0 16px; overflow: hidden; }}
.bento .product > :not(.art), .grid-4 .product > :not(.product-media) {{ margin-inline: 16px; }}
.bento .product::before, .grid-4 .product::before {{ content: "● ● ●"; padding: 8px 16px; border-bottom: 1px solid var(--border-subtle); color: var(--text-secondary);
  font-size: var(--text-caption); line-height: 1; letter-spacing: 0.2em; }}
.bento .art {{ height: 208px; border-radius: 0; margin-top: -12px; }}
.faq {{ counter-reset: line; border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); background: var(--bg-elevated); }}
.faq-item {{ counter-increment: line; padding-inline: 24px; }} .faq-item:last-child {{ border-bottom: 0; }}
.faq-q > span:first-child::before {{ content: counter(line, decimal-leading-zero) "  "; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
{D} {{ .t-display {{ font-size: var(--text-h1); line-height: 1.1; }} .s-hero .split {{ grid-template-columns: 1fr 1fr; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }} }}
"""

CSS["e-commerce"] = f"""
.s-hero {{ padding-block: calc(var(--section-y) / 2); }}
.grid-4 {{ gap: 32px 24px; }}
.grid-4 .product > .btn {{ width: 100%; }}
@media (max-width: 767px) {{ .grid-4 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 24px 12px; }} .grid-4 .product > .btn {{ padding-inline: 8px; }}
  .s-hero .split > .art {{ aspect-ratio: 16 / 9 !important; }} }}
{D} {{
  .s-hero .split {{ grid-template-columns: 1fr 1fr; }}
  .s-hero .split > .art {{ height: 400px; aspect-ratio: auto !important; }}
  .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .z-rows {{ gap: 64px; }} .z-rows .art {{ aspect-ratio: 16 / 9 !important; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr 1fr; }}
}}
"""

CSS["ai-workspace"] = RAIL + COMPACT + f"""
:root {{ --rail-bg: var(--bg-surface); }}
.container {{ max-width: 1040px; }}
.s-nav .container {{ max-width: none; }}
.s-alt {{ background: var(--bg-primary); }}
.hero-centered .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
.hero-panel {{ padding: 16px; background: var(--bg-elevated); border: 1px solid var(--border-strong); border-radius: var(--radius-lg); }}
.hero-panel .art {{ border-radius: var(--radius-md); }}
.metrics {{ gap: 8px; padding-block: 0; border: 0; }}
.metric {{ padding: 16px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); }}
.metric dt {{ font-size: var(--text-body); font-weight: 600; }}
.bento {{ gap: 16px; }}
.bento .product {{ padding: 16px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); }}
.bento .art {{ height: 176px; border-radius: var(--radius-md); }}
.faq {{ gap: 8px; border: 0; }} .faq-item {{ padding-inline: 16px; border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); }}
.z-rows {{ gap: 32px; }}
{D} {{ .s-hero-centered {{ padding-block: 64px; }} .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }} .s-faq .split {{ grid-template-columns: minmax(0, 1fr); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr 1fr; }} }}
"""

CSS["dashboard-minimalism"] = f"""
.s-alt {{ background: var(--bg-primary); }}
.s-metrics .metrics {{ border: 0; padding-block: 0; gap: 48px; }}
.metric dt {{ font-size: var(--text-h1); line-height: 1.1; letter-spacing: -0.03em; }}
.metric dd {{ color: var(--text-secondary); }}
.s-metrics {{ padding-block: var(--section-y); }}
.bento {{ gap: 48px 32px; }}
.hero-editorial > .art {{ aspect-ratio: 3 / 1 !important; }}
.faq {{ border: 0; }}
{D} {{
  .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); }}
  .bento {{ grid-template-columns: repeat(4, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento .art {{ height: 208px; }}
  .bento:has(> :nth-child(3):last-child) {{ grid-template-columns: repeat(3, 1fr); }} .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .bento .product-meta {{ flex-direction: column; gap: 8px; align-items: flex-start; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 4fr 8fr; }}
  .z-rows > .split > .art, .z-rows > .split > .pp, .z-rows > .split.is-flipped > :first-child {{ order: 2; }}
  .z-rows .t-h2 {{ font-size: var(--text-h3); line-height: 1.3; }} .z-rows .art {{ aspect-ratio: 21 / 9 !important; }}
}}
.kpis {{ gap: 48px; background: none; border: 0; }} .kpi {{ padding: 0; }}
"""

CSS["brutalist"] = SQUARE + f"""
.s-nav {{ background: var(--bg-primary); border-bottom: 4px solid var(--text-primary); -webkit-backdrop-filter: none; backdrop-filter: none; }}
.s + .s {{ border-top: 4px solid var(--text-primary); }}
.s-alt {{ background: var(--bg-primary); }}
.t-display, .t-h1, .t-h2 {{ text-transform: uppercase; letter-spacing: -0.04em; line-height: 1; }}
.t-display {{ max-width: none; }}
.btn, .input, .tab, .filter {{ border: 2px solid var(--text-primary); border-radius: 0; }}
.metrics {{ gap: 0; padding: 0; border: 2px solid var(--text-primary); }}
.metric {{ padding: 24px; outline: 1px solid var(--text-primary); }}
.bento, .grid-4 {{ gap: 8px; padding: 4px; border: 2px solid var(--text-primary); overflow: hidden; }}
.bento .product, .grid-4 .product {{ padding: 16px; background: var(--bg-primary); box-shadow: 0 0 0 4px var(--bg-primary), 0 0 0 6px var(--text-primary); }}
.art {{ border: 2px solid var(--text-primary); }}
.s-hero-overlay > .art {{ border: 0; }}
.faq, .faq-item {{ border-color: var(--text-primary); border-width: 2px; }}
.z-rows {{ gap: 0; border: 2px solid var(--text-primary); }}
.z-rows > .split {{ gap: 0; border-bottom: 2px solid var(--text-primary); }} .z-rows > .split:last-child {{ border-bottom: 0; }}
.z-rows .art {{ border: 0; }} .z-rows > .split > .stack {{ padding: 24px; }}
{D} {{ .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr 1fr; }} .z-rows > .split > .stack {{ padding: 48px; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); }} }}
"""

CSS["neo-brutalism"] = f"""
.t-display, .t-h1, .t-h2, .t-h3, .t-h4, .nav-logo {{ font-weight: 600; }}
.s-band .band-note {{ color: inherit; }}
.s-alt {{ border-block: 0; background: var(--bg-primary); }}
.s-hero .split > .stack {{ padding: 32px; border: 2px solid var(--text-primary); background: var(--bg-elevated); box-shadow: 8px 8px 0 var(--accent); }}
.metrics {{ gap: 16px; padding-block: 0; border: 0; }}
.metric {{ padding: 24px; border: 2px solid var(--text-primary); background: var(--bg-elevated); box-shadow: 4px 4px 0 var(--text-primary); }}
.bento .product {{ padding: 16px; border: 2px solid var(--text-primary); background: var(--bg-elevated); box-shadow: 4px 4px 0 var(--text-primary); }}
.bento .product > .art {{ box-shadow: none; }}
.faq {{ gap: 16px; border: 0; }}
.faq-item {{ padding-inline: 24px; border: 2px solid var(--text-primary); background: var(--bg-elevated); }}
.z-rows > .split > .stack {{ padding: 24px; border: 2px solid var(--text-primary); background: var(--bg-elevated); }}
{D} {{ .s-hero .split {{ grid-template-columns: 1fr 1fr; }} .metrics {{ grid-template-columns: repeat(4, 1fr); }} .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .s-hero .split > .stack {{ padding: 48px; }}
  .bento {{ gap: 24px; grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }} }}
"""

TONAL = "color-mix(in srgb, var(--accent) 8%, var(--bg-elevated))"
CSS["material-design"] = f"""
.s-nav {{ background: var(--bg-elevated); border-bottom: 0; box-shadow: var(--shadow-sm); -webkit-backdrop-filter: none; backdrop-filter: none; }}
.s-alt {{ background: var(--bg-primary); }}
.btn, .filter, .tab {{ border-radius: 9999px; }}
.metrics {{ gap: 16px; padding-block: 0; border: 0; }}
.metric, .z-item {{ padding: 24px; border: 0; border-radius: var(--radius-lg); background: {TONAL}; }}
.bento, .grid-4 {{ gap: 24px; }}
.bento .product, .grid-4 .product {{ padding: 0 0 16px; border-radius: var(--radius-lg); background: var(--bg-elevated); box-shadow: var(--shadow-sm); overflow: hidden;
  transition: box-shadow var(--duration) var(--ease); }}
.bento .product:hover, .grid-4 .product:hover {{ box-shadow: var(--shadow-md); }}
.bento .product > :not(.art), .grid-4 .product > :not(.product-media) {{ margin-inline: 16px; }}
.bento .art, .grid-4 .art {{ border-radius: 0; }}
.faq {{ gap: 8px; border: 0; }} .faq-item {{ padding-inline: 24px; border: 0; border-radius: var(--radius-lg); background: {TONAL}; }}
.z-rows {{ gap: 24px; }} .z-rows > .split {{ padding: 24px; border-radius: var(--radius-lg); background: {TONAL}; }}
{D} {{ .s-hero .split {{ grid-template-columns: 1fr 1fr; }} .metrics {{ grid-template-columns: repeat(4, 1fr); }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }} }}
"""

CSS["apple-minimalism"] = f"""
.s-alt {{ background: var(--bg-primary); }}
.hero-panel {{ padding: 0; overflow: hidden; }} .hero-panel .art {{ border-radius: var(--radius-lg); }}
.s-metrics .metrics {{ border: 0; padding-block: 0; }}
.bento {{ gap: 16px; }}
.bento .product {{ padding: 32px; border-radius: var(--radius-lg); background: var(--bg-surface); }}
.bento .product > .art {{ order: 2; border-radius: var(--radius-md); }}
.z-rows {{ gap: 16px; }}
.z-rows > .split {{ padding: 32px; border-radius: var(--radius-lg); background: var(--bg-surface); }}
.z-rows > .split > .stack {{ order: -1; }}
.s-band {{ background: var(--bg-surface); color: var(--text-primary); }}
.s-band .btn-inverse {{ background: var(--action); color: var(--action-fg); }} .s-band .link-arrow {{ color: var(--action-ink); }}
.band-note {{ color: var(--text-secondary); }}
{D} {{
  .hero-panel .art {{ aspect-ratio: 2 / 1 !important; }}
  .s-bento .section-head {{ align-items: center; text-align: center; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .bento .art {{ height: 360px; }}
  .z-rows {{ display: grid; grid-template-columns: repeat(2, 1fr); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: space-between; gap: 32px; padding: 48px; }}
  .z-rows > .split:first-child {{ grid-column: 1 / -1; grid-template-columns: 5fr 7fr; align-items: center; }}
  .z-rows .art {{ aspect-ratio: 16 / 9 !important; }}
}}
"""

CSS["grid-magazine"] = SQUARE + f"""
.s-alt {{ background: var(--bg-primary); }}
.hero-editorial {{ border-top: 4px solid var(--text-primary); padding-top: 24px; }}
.s-bento .section-head, .s-faq .section-head {{ padding-top: 16px; border-top: 2px solid var(--text-primary); }}
{D} {{
  .hero-editorial {{ display: grid; grid-template-columns: 8fr 4fr; gap: 24px 48px; align-items: start; }}
  .hero-editorial > .eyebrow, .hero-editorial > .t-display {{ grid-column: 1 / -1; }}
  .hero-editorial > .t-display {{ font-size: var(--text-display); max-width: 20ch; }}
  .hero-editorial > .art {{ grid-column: 1; grid-row: 3; margin-top: 16px; aspect-ratio: 16 / 9 !important; }}
  .hero-editorial > .hero-editorial-row {{ margin-top: 16px; grid-column: 2; grid-row: 3; grid-template-columns: minmax(0, 1fr); align-self: stretch; align-content: start; padding-left: 32px; border-left: 1px solid var(--border-strong); }}
  .hero-editorial-row .row {{ justify-content: flex-start; }}
  .bento {{ grid-template-columns: 8fr 4fr; gap: 24px 48px; }}
  .bento > * {{ grid-column: 2; }}
  .bento > :first-child {{ grid-column: 1; grid-row: 1 / span 3; padding-right: 48px; border-right: 1px solid var(--border-strong); }}
  .bento > :first-child .art {{ height: 520px; }} .bento > :nth-child(2) {{ margin-top: 16px; }}
  .bento > :not(:first-child) {{ display: grid; grid-template-columns: 128px minmax(0, 1fr); column-gap: 16px; align-content: start; padding-bottom: 24px; border-bottom: 1px solid var(--border-subtle); }}
  .bento > :not(:first-child) .art {{ grid-row: 1 / span 2; height: 128px; }}
  .bento > :not(:first-child) .product-meta {{ flex-direction: column; gap: 4px; align-items: flex-start; }}
  .bento > :nth-child(3):last-child {{ grid-column: 2; }}
  .z-rows {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 16px; padding-inline: 24px; border-left: 1px solid var(--border-subtle); }}
  .z-rows > .split:first-child {{ padding-left: 0; border-left: 0; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ aspect-ratio: 4 / 3 !important; }} .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
}}
"""

CSS["masonry"] = f"""
.s-alt {{ background: var(--bg-primary); }}
.bento {{ gap: 32px 24px; }}
{D} {{
  .bento {{ grid-template-columns: repeat(3, 1fr); align-items: start; }} .bento-wide {{ grid-column: auto; }}
  .bento > :nth-child(1) {{ grid-column: 1; grid-row: 1 / span 2; }} .bento > :nth-child(1) .art {{ height: 640px; }}
  .bento > :nth-child(2) {{ grid-column: 2; margin-top: 32px; }} .bento > :nth-child(2) .art {{ height: 304px; }}
  .bento > :nth-child(3), .bento > :nth-child(3):last-child {{ grid-column: 3; grid-row: 1 / span 2; margin-top: 64px; }} .bento > :nth-child(3) .art {{ height: 520px; }}
  .bento > :nth-child(4) {{ grid-column: 2; grid-row: 2; }} .bento > :nth-child(4) .art {{ height: 240px; }}
  .z-rows {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 24px; align-items: start; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 24px; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows > .split:nth-child(2) {{ margin-top: 64px; }} .z-rows > .split:nth-child(2) .art {{ aspect-ratio: 4 / 5 !important; }}
  .z-rows > .split:nth-child(3) {{ margin-top: 32px; }}
  .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
}}
"""

CSS["fullscreen-hero"] = f"""
.s-hero-overlay {{ min-height: calc(100svh - 64px); }}
.hero-overlay-copy {{ padding-block: 96px 80px; }}
{D} {{ .s-hero-overlay .hero-copy-panel {{ max-width: 56rem; }}
  .s-metrics .metrics {{ grid-template-columns: repeat(4, 1fr); border-top: 0; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr 1fr; }}
  .bento {{ gap: 24px; }} .bento .art {{ height: 440px; }} }}
"""

CSS["sidebar-navigation"] = RAIL + f"""
:root {{ --rail-bg: var(--bg-primary); }}
{D} {{ .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .nav-logo {{ font-size: var(--text-h3); }} .nav-link {{ padding-inline: 0; }} .nav-link:hover {{ background: none; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .s-faq .split {{ grid-template-columns: 4fr 8fr; }} }}
"""

CSS["command-center"] = HAIRLINE_GRID + COMPACT + f"""
.s {{ padding-block: calc(var(--section-y) / 4); }}
.s-hero {{ padding-block: calc(var(--section-y) / 2); }}
.s-alt {{ background: var(--bg-primary); }}
.bento, .grid-4, .metrics {{ border-radius: var(--radius-sm); border-color: var(--border-strong); background: var(--border-strong); }}
.metric dt {{ font-size: var(--text-h2); line-height: 1.1; }}
.z-rows {{ gap: 1px; border: 1px solid var(--border-strong); border-radius: var(--radius-sm); overflow: hidden; background: var(--border-strong); }}
.z-rows > .split {{ padding: 16px; background: var(--bg-primary); }}
.bento .product {{ padding: 16px; }} .bento .art {{ height: 176px; border-radius: var(--radius-sm); }}
.s-bento .bento, .s-grid .grid-4 {{ margin-top: 16px; }}
.faq {{ border: 1px solid var(--border-strong); border-radius: var(--radius-sm); }} .faq-item {{ padding-inline: 16px; }} .faq-item:last-child {{ border-bottom: 0; }}
{D} {{
  .container {{ max-width: 1440px; }}
  .s-hero .split {{ grid-template-columns: 1fr 1fr; }} .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .s-hero .split > .art {{ height: 320px; aspect-ratio: auto !important; border-radius: var(--radius-sm); }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); }}
  .bento {{ grid-template-columns: repeat(4, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento .product-meta {{ flex-direction: column; gap: 8px; align-items: flex-start; }}
  .bento:has(> :nth-child(3):last-child) {{ grid-template-columns: repeat(3, 1fr); }} .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .z-rows {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 16px; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ aspect-ratio: 21 / 9 !important; border-radius: var(--radius-sm); }} .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
}}
"""

CSS["multi-column"] = COMPACT + f"""
.s-alt {{ background: var(--bg-primary); }}
{D} {{
  .container {{ max-width: 1440px; }}
  .s-hero .split {{ grid-template-columns: 1fr 1fr; gap: 0; align-items: stretch; border-block: 1px solid var(--border-strong); }}
  .s-hero .split > .stack {{ padding: 48px 48px 48px 0; border-right: 1px solid var(--border-strong); justify-content: center; }}
  .s-hero .split > .art, .s-hero .split > .pp {{ margin: 24px 0 24px 24px; width: auto; height: auto; aspect-ratio: 4 / 3 !important; }}
  .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); gap: 0; padding-block: 0; }}
  .metric {{ padding: 24px; border-left: 1px solid var(--border-subtle); }} .metric:first-child {{ border-left: 0; padding-left: 0; }}
  .z-rows, .bento {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; border-block: 1px solid var(--border-strong); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 16px; padding: 24px; border-left: 1px solid var(--border-subtle); }}
  .z-rows > :first-child, .bento > :first-child {{ border-left: 0; padding-left: 0; }}
  .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ aspect-ratio: 4 / 3 !important; }} .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
  .bento {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }} .bento:has(> :nth-child(3):last-child) {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  .bento {{ column-gap: 8px; }} .bento > * {{ grid-column: auto !important; padding: 24px 16px 24px 24px; border-left: 1px solid var(--border-subtle); }} .bento .art {{ height: 208px; }}
  .bento .product-meta {{ flex-direction: column; gap: 8px; align-items: flex-start; }}
  .s-faq .split {{ grid-template-columns: minmax(0, 1fr); }} .faq {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 48px; align-items: start; }}
}}
"""

CSS["asymmetric-split"] = f"""
.art {{ border-radius: 0; }}
.s-alt {{ background: var(--bg-primary); }}
{D} {{
  .s-hero .split {{ grid-template-columns: 8fr 4fr; gap: 0; align-items: stretch; border: 1px solid var(--border-strong); }}
  .s-hero .split > .stack {{ padding: 64px; justify-content: center; }}
  .s-hero .split > .art {{ height: 100%; aspect-ratio: auto !important; }}
  .s-hero .split > .pp {{ align-self: center; border-radius: 0; border-width: 0 0 0 1px; }}
  .metrics {{ grid-template-columns: 8fr 4fr; gap: 0; padding: 0; border: 1px solid var(--border-strong); }}
  .metric {{ padding: 24px 32px; outline: 1px solid var(--border-subtle); }} .metric:nth-child(4n + 3) {{ order: 1; }} .metric:nth-child(4n + 4) {{ order: 2; }}
  .z-rows {{ gap: 0; border: 1px solid var(--border-strong); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ gap: 0; align-items: stretch; border-bottom: 1px solid var(--border-strong); }} .z-rows > .split:last-child {{ border-bottom: 0; }}
  .z-rows > .split {{ grid-template-columns: 8fr 4fr; }} .z-rows > .split.is-flipped {{ grid-template-columns: 4fr 8fr; }}
  .z-rows > .split > .stack {{ padding: 32px; justify-content: center; }} .z-rows .t-h2 {{ font-size: var(--text-h3); line-height: 1.3; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
  .z-rows .art {{ height: 400px; aspect-ratio: auto !important; }}
  .bento {{ grid-template-columns: repeat(12, 1fr); gap: 32px 24px; }}
  .bento > :nth-child(4n + 1), .bento > :nth-child(4n + 4) {{ grid-column: span 8; }} .bento > :nth-child(4n + 2), .bento > :nth-child(4n + 3) {{ grid-column: span 4; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
  .bento .art {{ height: 360px; }}
  .s-faq .split {{ grid-template-columns: 4fr 8fr; }} .band {{ grid-template-columns: 8fr 4fr; }}
}}
"""

CSS["layered-ui"] = f"""
.s-alt {{ position: relative; z-index: 1; margin-top: -32px; border-radius: var(--radius-lg) var(--radius-lg) 0 0; }}
.s-band {{ position: relative; z-index: 2; border-radius: var(--radius-lg) var(--radius-lg) 0 0; margin-top: -32px; }}
{D} {{
  .s-hero .split {{ grid-template-columns: repeat(12, 1fr); gap: 0; align-items: center; }}
  .s-hero .split > .stack {{ grid-column: 1 / 8; grid-row: 1; z-index: 1; padding: 48px; border-radius: var(--radius-lg); background: var(--bg-elevated); box-shadow: var(--shadow-md); }}
  .s-hero .split > .art, .s-hero .split > .pp {{ grid-column: 6 / 13; grid-row: 1; }}
  .s-hero .split > .art {{ height: 600px; aspect-ratio: auto !important; }}
  .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: repeat(12, 1fr); gap: 0; }}
  .z-rows > .split > .art, .z-rows > .split > .pp {{ grid-column: 1 / 9; grid-row: 1; }}
  .z-rows > .split > .stack {{ grid-column: 8 / 13; grid-row: 1; z-index: 1; padding: 32px; border-radius: var(--radius-lg); background: var(--bg-elevated); box-shadow: var(--shadow-md); }}
  .z-rows > .split.is-flipped > .art, .z-rows > .split.is-flipped > .pp {{ grid-column: 5 / 13; }}
  .z-rows > .split.is-flipped > .stack {{ grid-column: 1 / 6; }}
  .z-rows .t-h2 {{ font-size: var(--text-h3); line-height: 1.3; }}
  .bento .product > .product-meta {{ position: relative; z-index: 1; margin: -48px 16px 0; padding: 16px; border-radius: var(--radius-md); background: var(--bg-elevated); box-shadow: var(--shadow-sm); }}
  .bento .product > .btn-link {{ margin-left: 16px; }}
}}
"""

CSS["glass-dashboard"] = RAIL + TILES + STORY_TILES + COMPACT + f"""
:root {{ --rail-bg: color-mix(in srgb, var(--bg-elevated) 86%, transparent); }}
.s-alt {{ background: transparent; }}
.metrics {{ border: 0; background: none; box-shadow: none; padding: 0; -webkit-backdrop-filter: none; backdrop-filter: none; }}
.metric, .bento .product, .grid-4 .product, .z-rows > .split, .z-item {{ border: 1px solid color-mix(in srgb, var(--text-primary) 12%, transparent); border-radius: var(--radius-lg);
  background: color-mix(in srgb, var(--bg-elevated) 78%, transparent); -webkit-backdrop-filter: blur(24px); backdrop-filter: blur(24px); }}
.z-rows > .split, .z-item {{ padding: 24px; }}
.bento .art {{ height: 208px; border-radius: var(--radius-md); }}
{D} {{ .metrics {{ grid-template-columns: repeat(4, 1fr); }} .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }}
  .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }} .t-display {{ font-size: var(--text-h1); line-height: 1.1; }} .s-hero .split {{ grid-template-columns: 1fr 1fr; }} }}
"""

CSS["data-dense"] = COMPACT + f"""
.s {{ padding-block: calc(var(--section-y) / 4); }}
.s-hero {{ padding-block: calc(var(--section-y) / 2); }}
.s-alt {{ background: var(--bg-primary); }}
.s-hero .art {{ max-height: 320px; }}
.metrics {{ gap: 8px 24px; padding-block: 16px; }} .metric dt {{ font-size: var(--text-h4); }}
.bento {{ gap: 0 48px; margin-top: 16px; border-top: 1px solid var(--border-strong); }}
.bento .product {{ display: grid; grid-template-columns: 96px minmax(0, 1fr); grid-template-rows: auto auto; column-gap: 16px; row-gap: 0; align-items: center; padding-block: 12px; border-bottom: 1px solid var(--border-subtle); }}
.bento .product > .art {{ grid-row: 1 / span 2; width: 96px; height: 96px; border-radius: var(--radius-sm); }}
.z-rows {{ gap: 0; border-top: 1px solid var(--border-strong); }}
.z-rows > .split, .z-rows > .split.is-flipped {{ padding-block: 16px; border-bottom: 1px solid var(--border-subtle); gap: 16px; }}
.z-rows .art, .z-rows .pp {{ max-height: 208px; }} .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
{D} {{
  .container {{ max-width: 1440px; }} .t-display {{ font-size: var(--text-h1); line-height: 1.1; }}
  .s-hero .split {{ grid-template-columns: 8fr 4fr; }} .s-hero .split > .art {{ height: 320px; aspect-ratio: auto !important; }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); }}
  .bento {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 240px minmax(0, 1fr); }} .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ height: 144px; aspect-ratio: auto !important; border-radius: var(--radius-sm); }}
  .z-rows > .split > .stack {{ display: grid; grid-template-columns: 4fr 8fr; column-gap: 24px; align-items: baseline; }}
  .s-faq .split {{ grid-template-columns: minmax(0, 1fr); }} .faq {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 48px; align-items: start; }}
}}
@media (min-width: 768px) and (max-width: 1023px) {{ .bento {{ grid-template-columns: minmax(0, 1fr); }} .bento-wide, .bento > :nth-child(3):last-child {{ grid-column: auto; }} }}
"""

CSS["marketplace"] = f"""
.s-hero {{ padding-block: calc(var(--section-y) / 2); background: var(--bg-surface); }}
.s-grid.s-alt {{ background: var(--bg-primary); }}
.grid-4 {{ gap: 16px; }}
.grid-4 .product {{ padding: 12px; border: 1px solid var(--border-subtle); border-radius: var(--radius-md); background: var(--bg-elevated); }}
.grid-4 .product > .btn {{ width: 100%; }}
.s-grid .tabs {{ flex-wrap: nowrap; overflow-x: auto; padding-bottom: 8px; }} .s-grid .tab {{ flex: none; }}
@media (max-width: 767px) {{ .s-hero .split > .art {{ aspect-ratio: 16 / 9 !important; }} }}
{D} {{
  .container {{ max-width: 1440px; }}
  .s-hero .split {{ grid-template-columns: 8fr 4fr; }} .s-hero .split > .art {{ height: 240px; aspect-ratio: auto !important; }}
  .t-display {{ font-size: var(--text-h1); line-height: 1.1; max-width: 24ch; }}
  .grid-4 .art {{ aspect-ratio: 1 / 1 !important; }}
  .z-rows {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: minmax(0, 1fr); align-content: start; gap: 16px; }} .z-rows > .split.is-flipped > :first-child {{ order: 0; }}
  .z-rows .art {{ aspect-ratio: 16 / 9 !important; }} .z-rows .t-h2 {{ font-size: var(--text-h4); line-height: 1.25; }} .z-rows .t-lead {{ font-size: var(--text-body); }}
}}
"""

CSS["portfolio-showcase"] = f"""
.s-alt {{ background: var(--bg-primary); }}
.s-hero-editorial .hero-editorial > .art {{ display: none; }}
.s-hero-editorial {{ padding-bottom: calc(var(--section-y) / 2); }}
.s-bento .product-meta p {{ font-size: var(--text-caption); }}
.bento .art, .z-rows .art {{ border-radius: 0; }}
{D} {{
  .container {{ max-width: 1440px; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); gap: 64px 32px; align-items: start; }} .bento-wide {{ grid-column: auto; }}
  .bento .art {{ height: 560px; }} .bento > :nth-child(even) {{ margin-top: 96px; }}
  .bento > :nth-child(3):last-child {{ grid-column: auto; }}
  .s-bento .section-head .t-h2 {{ font-size: var(--text-h3); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 4fr 8fr; }} .z-rows > .split > .art, .z-rows > .split > .pp, .z-rows > .split.is-flipped > :first-child {{ order: 2; }}
}}
"""

CSS["storytelling-scroll"] = f"""
.z-rows {{ counter-reset: chapter; }}
.z-rows > .split {{ counter-increment: chapter; }}
.z-rows > .split > .stack::before {{ content: counter(chapter, decimal-leading-zero); font-family: var(--font-heading); font-size: var(--text-h2); line-height: 1; color: var(--action-ink); }}
.s-alt {{ background: var(--bg-primary); }}
{D} {{
  .s-hero-overlay {{ min-height: 100svh; }}
  .z-rows {{ gap: 0; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr 1fr; min-height: 88vh; align-items: start; gap: 96px; }}
  .z-rows .art, .z-rows .pp {{ position: sticky; top: 96px; }} .z-rows .art {{ height: 72vh; aspect-ratio: auto !important; }}
  .z-rows > .split > .stack {{ align-self: center; padding-block: 96px; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
}}
"""

CSS["dark-luxury"] = f"""
:root {{ --thread: color-mix(in srgb, var(--accent) 60%, var(--border-strong)); }}
.s-alt {{ background: var(--bg-primary); }}
.art, .hero-panel, .metric {{ border-radius: 0; }}
.t-display, .t-h1, .t-h2 {{ letter-spacing: -0.01em; }}
.s-metrics .metrics {{ border-block: 1px solid var(--thread); padding-block: 48px; }}
.section-head::after, .s-hero-overlay .eyebrow::after {{ content: ""; display: block; width: 64px; height: 1px; margin-top: 16px; background: var(--thread); }}
.s-hero-overlay .eyebrow::after {{ background: currentColor; }}
.faq, .faq-item {{ border-color: var(--thread); }}
.s-band {{ background: var(--bg-surface); color: var(--text-primary); border-block: 1px solid var(--thread); }}
.s-band .btn-inverse {{ background: var(--action); color: var(--action-fg); }} .s-band .link-arrow {{ color: var(--action-ink); }} .band-note {{ color: var(--text-secondary); }}
{D} {{
  .s-hero-overlay {{ min-height: calc(100svh - 64px); }}
  .metric {{ padding-left: 32px; border-left: 1px solid var(--thread); }} .metric:first-child {{ padding-left: 0; border-left: 0; }}
  .metrics {{ grid-template-columns: repeat(4, 1fr); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr 1fr; gap: 96px; }} .z-rows .art {{ aspect-ratio: 4 / 5 !important; max-height: 640px; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); gap: 64px 48px; }} .bento-wide {{ grid-column: auto; }} .bento .art {{ height: 520px; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }}
}}
"""

CSS["organic-fluid"] = f"""
.s-hero .split > .art {{ border-radius: 62% 38% 46% 54% / 52% 58% 42% 48%; }}
.z-rows > .split:nth-child(odd) .art {{ border-radius: 44% 56% 60% 40% / 56% 44% 56% 44%; }}
.z-rows > .split:nth-child(even) .art {{ border-radius: 58% 42% 40% 60% / 44% 56% 44% 56%; }}
.s-alt {{ border-radius: clamp(32px, 6vw, 96px); margin-inline: 0; }}
.s-band {{ border-radius: clamp(32px, 6vw, 96px) clamp(32px, 6vw, 96px) 0 0; }}
.btn, .filter, .tab {{ border-radius: 9999px; }}
.s-metrics .metrics {{ border: 0; padding-block: 0; }}
.faq {{ gap: 16px; border: 0; }}
.faq-item {{ padding-inline: 24px; border: 0; border-radius: var(--radius-lg); background: var(--bg-surface); }} .s-alt .faq-item {{ background: var(--bg-elevated); }}
{D} {{ .s-hero .split {{ grid-template-columns: 1fr 1fr; }} .s-hero .split > .art {{ aspect-ratio: 1 / 1 !important; max-height: 600px; object-fit: cover; }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 1fr 1fr; }}
  .bento {{ grid-template-columns: repeat(2, 1fr); }} .bento-wide {{ grid-column: auto; }} .bento > :nth-child(3):last-child {{ grid-column: 1 / -1; }} }}
"""


# A design studio's own site: one ground, one typeface voice, labels in a narrow left column, the accent kept for
# the one place the visitor is asked to act (the closing band), a very large name closing the page.
CSS["studio-minimal"] = HEAD_LEFT + f"""
.s-alt {{ background: var(--bg-primary); }}
/* tighter than the base rhythm: two sections apart is one gap, not a screen of nothing (user: "quá nhiều khoảng trắng") */
.s {{ padding-block: calc(var(--section-y) * 0.75); }}
.art, .hero-editorial > .art, .bento .art, .z-rows .art {{ border-radius: var(--radius-sm); }}
.t-display, .t-h1, .t-h2 {{ letter-spacing: -0.035em; }}
.t-display {{ line-height: 1.02; }}
.eyebrow {{ color: var(--text-secondary); letter-spacing: 0; text-transform: none; }}
.s-metrics .metrics {{ gap: 0; padding: 0; border: 0; border-top: 1px solid var(--border-subtle); }}
/* each figure spans two rows of the list's grid (subgrid): every value starts on one line, every label on the next,
   whatever wraps; never labels pushed to the bottom at different heights (user: "cái lên cái xuống") */
.metrics {{ grid-auto-rows: auto; }}
.metric {{ display: grid; grid-row: span 2; grid-template-rows: subgrid; row-gap: 32px; align-content: start; padding: 24px 0; }}
.metric dt {{ font-size: var(--text-display); line-height: 1; letter-spacing: -0.04em; }}
.metric dd::before {{ content: ""; display: inline-block; width: 8px; height: 8px; margin-right: 8px; border-radius: 50%;
  background: var(--text-secondary); vertical-align: middle; }}
.s-band {{ background: var(--accent); color: var(--accent-fg); }}
.s-band .t-h2, .s-band .band-note, .s-band .link-arrow {{ color: var(--accent-fg); }}
.s-band .btn-inverse {{ background: var(--accent-fg); color: var(--accent); }}
.s-footer {{ border-top: 0; }}
.footer-word {{ display: block; }}
/* the product's own interface in a device: a dark bezel, the screen inside it */
.s-hero-editorial .pp, .s-hero .pp {{ border: 12px solid var(--text-primary); border-radius: var(--radius-lg); }}
/* the names are the list: larger than the section's own title */
.work-name {{ font-size: var(--text-h2); letter-spacing: -0.035em; }}
.s-work .section-head .t-h2 {{ font-size: var(--text-h4); }}
@media (max-width: 1023px) {{ .metrics {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
{D} {{
  /* no opening rule takes the first row here (swiss-grid has one): the head starts level with the content */
  .s-bento > .container > .section-head, .s-grid > .container > .row, .s-scroller > .container > .section-head {{ grid-row: 1 / span 4; }}
  .t-display {{ max-width: 18ch; }}
  .metric + .metric {{ padding-left: 24px; border-left: 1px solid var(--border-subtle); }}
  .z-rows > .split, .z-rows > .split.is-flipped {{ grid-template-columns: 3fr 9fr; align-items: start; }}
  .z-rows > .split > .art, .z-rows > .split > .pp, .z-rows > .split.is-flipped > :first-child {{ order: 2; }}
  .z-rows .t-h2 {{ font-size: var(--text-h3); }}
  .band {{ grid-template-columns: 9fr 3fr; }}
}}
"""


# Figures set very large (display / h1 / h2) are for short numbers ("14 ngày"). A list with a worded value
# ("Trên điện thoại", "Miễn phí") would wrap it to three lines beside one-line neighbours: the template marks
# such a list `is-words` and these styles drop the whole row to one smaller size (h2: one line in a quarter column), so the row stays level.
_BIG_FIGURE = re.compile(r"\.metric dt \{ ?font-size: var\(--text-(?:display|h1|h2)\)")
WORDED_FIGURES = ".s-metrics .metrics.is-words .metric dt { font-size: var(--text-h2); line-height: 1.1; letter-spacing: -0.03em; }\n"


def layout_css(style_id: str | None) -> str:
    if style_id not in CSS:
        return "/* Layout: no named style — the layout pillar's own composition (base.css). */\n"
    css = CSS[style_id].strip() + "\n"
    if _BIG_FIGURE.search(css):
        css += WORDED_FIGURES
    return f"/* Layout style: {style_id} (agents/layout_library.py). Tokens only. */\n{PREVIEW_FIT}{css}"
