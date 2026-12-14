"""What a Creative landing page must have, checked after the sections are planned (Creative only).

The blueprints pick sections by page kind, not by what a visitor needs to decide. A software page came out
with plans and customer quotes in its copy and no part of the page showing them: no prices, nobody vouching.
Here each kind of site lists the parts a visitor looks for before acting, and the page gets the ones it is
missing, but only when there is something true or sample-marked to put in them:

- prices the page would otherwise never show (plans, services, courses) -> a pricing section;
- what customers said -> a testimonials section (with the owner's own content given, only their real reviews).

A brief that listed its own sections is the user's order of the page and is left as it is.
"""

from __future__ import annotations

from chromaswarm.agents.planner import BRIEF_SECTIONS, FULL_WIDTH, Interactive, Section
from chromaswarm.state_machine.pipeline_state import Domain, PipelineState

def _i(id_: str, role: str, behavior: str) -> Interactive:
    return Interactive(id=id_, role=role, behavior=behavior)


# Creative-only sections, registered into the planner's brief sections (planner.py imports this module last).
CREATIVE_SECTIONS: dict[str, Section] = {
    "work": Section(id="work", name="Featured work", structure="work-list",
                    content="Item names as a list beside one large photo; the hovered / chosen name shows its photo",
                    interactive=[_i("work-name", "button", "show this item's photo"), _i("work-open", "link", "open this item")]),
    "pricing": Section(id="pricing", name="Pricing", structure="price-plans",
                       content="The plans / services with their prices side by side; each opens the order form",
                       interactive=[_i("plan-choose", "button", "open the order form for this plan")]),
}
BRIEF_SECTIONS.update(CREATIVE_SECTIONS)

# Parts a visitor of each kind of site looks for before acting (beyond hero, facts, FAQ and closing).
NEEDS: dict[Domain, tuple[str, ...]] = {
    Domain.SAAS: ("pricing", "testimonials"),
    Domain.EDTECH: ("pricing", "testimonials"),
    Domain.BOOKING: ("pricing", "testimonials"),
    Domain.ECOMMERCE: ("testimonials",),
    Domain.OTHER: ("testimonials",),
}
# Structures that already show the offer's list with its prices.
SHOWS_PRICES = {"price-plans", "price-list", "plan-cards", "grid-4", "sidebar-grid-4"}


def _has_prices(state: PipelineState) -> bool:
    """Two or more priced lines in the list the copy will use: the owner's, else the industry pack's, else the
    domain's samples. Read directly: building the copy would plan the page again (menu links), a loop."""
    from chromaswarm.developer.content import DEFAULTS  # local: content imports the planner
    from chromaswarm.developer.industry import pack_for
    from chromaswarm.developer.real_content import RealContent
    real = RealContent.model_validate(state.real_content or {})
    if real.given():
        prices = [i.price for i in real.items]
    elif (pk := pack_for(state)) and "items" in pk:
        prices = [price for _, _, price, _ in pk["items"]]
    else:
        prices = [i.price for i in DEFAULTS.get(state.domain or Domain.OTHER, DEFAULTS[Domain.ECOMMERCE])["items"]]
    return sum(1 for p in prices if p) >= 2


def _has_quotes(state: PipelineState) -> bool:
    from chromaswarm.developer.real_content import RealContent  # local: keeps planner import-light
    real = RealContent.model_validate(state.real_content or {})
    return bool(real.reviews) if real.given() else True  # samples always carry two marked sample quotes


def missing(sections: list[Section], state: PipelineState) -> list[str]:
    """The needed parts this page lacks and has content for, in page order."""
    structures = {s.structure for s in sections}
    out = []
    for need in NEEDS.get(state.domain or Domain.OTHER, ()):
        if need == "pricing" and not structures & SHOWS_PRICES and _has_prices(state):
            out.append(need)
        if need == "testimonials" and "testimonials" not in structures and _has_quotes(state):
            out.append(need)
    return out


def _draws_its_product(state: PipelineState) -> bool:
    """Software with no screenshot of its own: the page draws the product's interface (content.product_ui)."""
    from chromaswarm.developer.uploads import own_files  # local: keeps planner import-light
    return state.domain is Domain.SAAS and not own_files(state, "product-image") \
        and not any(a.get("kind") == "image" for a in state.attachments)


def complete(sections: list[Section], state: PipelineState) -> list[Section]:
    """`sections` with the missing parts added before the FAQ (else the closing band, else the footer).
    Software without its own screenshots lists its plans as plans: a product grid would set each plan on a stock
    photo of an office (a layout style's `products` swap), so that grid becomes the pricing section."""
    if _draws_its_product(state) and any(s.structure == "grid-4" for s in sections) and _has_prices(state):
        sections = [BRIEF_SECTIONS["pricing"].model_copy(deep=True, update={"surface": s.surface})
                    if s.structure == "grid-4" else s for s in sections]
    add = missing(sections, state)
    if not add:
        return sections
    out = list(sections)
    at = next((n for n, s in enumerate(out) if s.structure == "accordion" or s.id in ("closing-cta", "site-footer")), len(out))
    for kind in add:
        sec = BRIEF_SECTIONS[kind].model_copy(deep=True)
        if out[at - 1].structure == sec.structure:
            continue
        out.insert(at, sec)
        at += 1
    body = [s for s in out if s.structure not in FULL_WIDTH and s.id != "hero" and s.id != "site-header" and s.id != "site-footer"]
    for n, s in enumerate(body):
        s.surface = "alt" if n % 2 == 0 and len(body) > 1 else None
    return out
