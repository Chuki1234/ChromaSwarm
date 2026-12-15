"""Creative page copy (owner: Creative): what the user's own words put on the page.

Split out of `content.py` (shared with Clone) so Creative changes stay in a Creative file: the brand read from
the prompt, the brief and the B4 form in place of the samples, the copywriter's validated text, and the photos
given to each item. `content.build_copy` (shared) calls these; Clone never reaches them with content of its own.
"""

from __future__ import annotations

import json
import re

from chromaswarm.agents.consultant import extract_cta, project_title
from chromaswarm.developer.content import HEADLINE, Item, PageCopy, nav_links
from chromaswarm.developer.industry import RULES as _INDUSTRY
from chromaswarm.developer.real_content import (
    RealContent,
    plain_subhead,
    true_facts,
    unbacked,
)
from chromaswarm.developer.uploads import public_path
from chromaswarm.state_machine.pipeline_state import Domain, PipelineState

# A brand comes after a word that introduces it ("tên", "tiệm", "quán cà phê", "khách sạn"…) as a run of
# capitalised words, and ends at the first lowercase word: "tiệm nail Hồng Nhung quận 7" -> "Hồng Nhung",
# "mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng" -> "Bếp Nhà Mây". Never the whole sentence, never cut short.
_INTRO = re.compile(r"(?<!\w)(?:tên(?:\s+là)?|thương hiệu|nhãn hiệu|brand|tiệm|quán|cửa hàng|shop|salon|spa|studio|"
                    r"công ty|nhà hàng|khách sạn|homestay|resort|villa|phòng khám|nha khoa|trung tâm|thẩm mỹ viện|"
                    r"cafe|café|tiệm bánh|thương hiệu riêng|xưởng|xưởng rang|lò|phần mềm|ứng dụng|nền tảng|app|"
                    r"ten|ten la|thuong hieu|tiem|quan|cua hang|xuong|cong ty|nha hang|phan mem|ung dung|nen tang)(?!\w)", re.I)
_QUOTED = re.compile(r"(?:tên|thương hiệu|brand)\s+(?:là\s+)?[“\"']([^”\"']{2,40})[”\"']", re.I)
_STOPS = {"ở", "tại", "muốn", "bán", "cho", "để", "với", "và", "quận", "phường", "huyện", "tp", "thành", "chuyên",
          "của", "gần", "trên", "dành", "cần", "mới", "có", "đang", "web", "website", "trang", "làm", "mở", "khu"}
PLACES = {"hà nội", "sài gòn", "đà nẵng", "đà lạt", "huế", "hội an", "nha trang", "phú quốc", "vũng tàu", "cần thơ",
          "hải phòng", "tp hcm", "tphcm", "hồ chí minh", "quảng ninh", "hạ long", "sa pa", "sapa", "quy nhơn", "biên hòa"}
# "StockPilot", "GunplaVN.net": a web address the owner uses as the name keeps its ending
CAMEL = re.compile(r"\b((?:[A-Z][a-z]+[A-Z][A-Za-z]+|[A-Z]{2,}[a-z][A-Za-z]*)(?:\.(?:com|net|vn|io|co|shop|store|app)(?:\.vn)?)?)\b")


def _capital_run(rest: str) -> str | None:
    words, lower_skipped = [], 0
    for raw in rest.split():
        w = raw.strip(",.;:!?()“”\"'")
        if not w:
            break
        if re.fullmatch(r"[QP]\d{1,2}", w):  # "Q3", "P7": a district, not part of the name
            break
        if w[:1].isupper() or (words and w[:1].isdigit()):
            words.append(w)
            if raw[-1:] in ",.;:!?)”\"'" or len(words) == 6:
                break
            continue
        if words or w.lower() in _STOPS or lower_skipped == 3:
            break
        lower_skipped += 1  # "tiệm *bánh* tên …", "quán *cà phê* …": what it is, before its name
    name = " ".join(words)
    return name if words and name.lower() not in PLACES and len(name) <= 48 else None


def named_brand(prompt: str) -> str | None:
    """The brand the prompt names ("tên Mộc Trà", "quán cà phê Gác Nhỏ", "StockPilot"), whole and exact;
    None when it names none (the B4 form or the brief gives it then)."""
    text = prompt or ""
    if m := _QUOTED.search(text):
        return m.group(1).strip()
    for m in _INTRO.finditer(text):
        if name := _capital_run(text[m.end():]):
            # "Tiệm Bánh Nhà Bơ": the capitalised intro word belongs to the name
            intro = m.group(0)
            return f"{intro} {name}" if intro[:1].isupper() and " " not in intro.strip() and intro.lower() != "tên" else name
    if m := CAMEL.search(text):
        return m.group(1)
    return None


def site_name(state: PipelineState) -> str:
    """The name of the site for the tab title, DESIGN.md and PRODUCT.md: the brand the user gave (brief,
    B4 form, prompt), else a short title of the project — never the opening of the prompt cut mid-sentence."""
    return ((state.brief or {}).get("brand") or (state.real_content or {}).get("brand")
            or named_brand(state.raw_prompt or "") or project_title(state.raw_prompt or "Dự án", limit=40).rstrip("…"))


def lead_photo(pool: list[str], text: str, domain) -> list[str]:
    """The opening photo shows what the business does when one of its trade's scenes does (a roastery: its roaster)."""
    from chromaswarm.developer.photos import CDN, HEROES, topic_of
    topic = topic_of(text, domain)
    for words, pid in HEROES.get(topic or "", []):
        if words.search(text):
            lead = next((u for u in pool if pid in u), f"{CDN}{pid}?auto=format&fit=crop&q=80")
            return [lead, *[u for u in pool if u != lead]]
    return pool


def item_photos(state: PipelineState, copy: PageCopy) -> PageCopy:
    """Curated stock photos go to the items they show (photos.item_photos), not by position: a page about
    sourdough never shows cupcakes on the sourdough card, and the hero photo is not repeated on a card.
    The user's own photos and the photo bot's (checked by eye for this brief) are left as they are."""
    if not copy.items or state.selected_page == "clone":
        return copy
    from chromaswarm.developer.photos import CDN, topic_ids, topic_of
    from chromaswarm.developer.photos import item_photos as photos_for
    brand = copy.brand
    text = f"{state.raw_prompt or ''} {brand} {state.pillars.scope or ''}"
    topic = topic_of(text, state.domain)
    curated = photos_for(topic, [i.name for i in copy.items], text) if topic else []
    stock = bool(topic and copy.images and copy.images[0].startswith(f"{CDN}{topic_ids(topic, text)[0]}"))
    pics = curated if stock or curated and state.item_photos is not None else [""] * len(copy.items)
    # photos found for single items (photo_bot.for_items, checked by eye for that item's name)
    found = state.item_photos or {}
    # (a curated photo of that very subject, checked by a person, comes first)
    pics = [pic if pic not in ("", "-") else found.get(i.name, {}).get("url") or pic for i, pic in zip(copy.items, pics)]
    if not stock:
        if state.item_photos is not None:
            # every item was searched by name: one without a photo of its own gets the trade's photo of that subject,
            # else the drawn placeholder, never whichever photo comes next in the pool
            pics = [pic or "-" for pic in pics]
        if not any(pics):
            return copy
        items = [i if i.image or not pic else i.model_copy(update={"image": pic}) for i, pic in zip(copy.items, pics)]
        by_name = {i.name: i.image for i in items}
        shown = {(i.image or "").split("?")[0] for i in items}
        return copy.model_copy(update={"items": items, "cards": [c if c.image or not by_name.get(c.name) else c.model_copy(update={"image": by_name[c.name]}) for c in copy.cards],
                                       **({"spare_images": story_photos(copy, topic, text, shown | {copy.images[0].split("?")[0]} if copy.images else shown,
                                                                                    [u for u in copy.images[1:] if u.split("?")[0] not in shown])} if state.item_photos is not None else {})})
    items = [i if i.image else i.model_copy(update={"image": pic}) for i, pic in zip(copy.items, pics)]
    by_name = {i.name: i.image for i in items}
    cards = [c if c.image or c.name not in by_name else c.model_copy(update={"image": by_name[c.name]}) for c in copy.cards]
    used = {u.split("?")[0] for u in [copy.images[0], *pics]}
    # a story row never shows what a card's name belongs to ("cold brew" beside "Rang theo đơn"): only scenes are spare
    spare = story_photos(copy, topic, text, used, [u for u in copy.images[1:] if u.split("?")[0] not in used])
    return copy.model_copy(update={"items": items, "cards": cards, "spare_images": spare})


def story_photos(copy: PageCopy, topic: str | None, text: str, used: set[str], spare: list[str]) -> list[str]:
    """The story's photos, those of what it tells first ("Rang theo đơn" → the roaster at work)."""
    from chromaswarm.developer.photos import CDN, HEROES, SUBJECTS
    told = " ".join(f"{t} {x}" for t, x in copy.story).lower()
    scenes = [pid for words, pid in HEROES.get(topic or "", []) if words.search(text)]
    if not scenes:
        return spare
    more = [f"{CDN}{pid}?auto=format&fit=crop&q=80" for pid in SUBJECTS if pid not in scenes
            and SUBJECTS[pid] and SUBJECTS[pid] == SUBJECTS[scenes[0]] and any(re.search(rf"\b{re.escape(w)}\b", told) for w in SUBJECTS[pid])]
    lead = [u for u in more if u.split("?")[0] not in used]
    return [*lead, *[u for u in spare if u.split("?")[0] not in {x.split("?")[0] for x in lead}]]


def guess_category(name: str, categories: list[str]) -> str:
    """The category an item's own name says it is in ("Bánh kem bắp" -> "Bánh kem"); "" when it does not say.
    Never a category handed out in turn: a filter would then show a croissant under "Bánh kem"."""
    low = name.lower()
    hits = [c for c in categories if c and c.lower() in low]
    return max(hits, key=len) if hits else ""


# A software pack's headline is a sample claim about a product the owner may not make: their own offer wins.
SOFTWARE_HEADLINES = {p["headline"] for _, p, doms in _INDUSTRY if doms == (Domain.SAAS,)}

def apply_real(copy: PageCopy, real: RealContent, written: bool = False) -> PageCopy:
    """The business's real content (B4 form) in place of the samples; empty fields keep the samples.

    `written`: applied again over the copywriter's text, which was given the same facts — only what
    must stay exactly as the user typed it (their list, numbers, customers' words, answers, contact)."""
    up: dict = {}
    if real.items:
        items = [Item(name=i.name, price=i.price, note=i.note, image=public_path(i.image) if i.image else "",
                      category=guess_category(i.name, copy.categories))
                 for i in real.items]
        up["items"] = items
        up["cards"] = items[:max(len(copy.cards), 3)]  # the owner's list, never sample features beside it
    if real.given():  # no sample number beside the owner's own: what they did not say is not shown
        up["facts"] = true_facts(real)
    if real.reviews:
        up["quotes"] = [(q, who or "Khách hàng") for q, who in real.reviews]
    if real.faqs:
        up["faqs"] = list(real.faqs)  # a sample question would come with a made-up answer
    if real.policy:
        up["faqs"] = [*up.get("faqs", []), *[p for p in real.policy if p[0] not in {q for q, _ in real.faqs}]]
    if real.contact:
        up["contact"] = real.contact  # shown as its own lines in the footer, never run into the © line
    if not written and real.given() and copy.lang == "vi":
        mine = " ".join([json.dumps(real.model_dump(), ensure_ascii=False)])
        if real.offer and len(real.offer) <= 64 and (copy.headline in HEADLINE.values() or copy.headline in SOFTWARE_HEADLINES):
            up["headline"] = real.offer[:1].upper() + real.offer[1:].rstrip(".")  # no trade's own headline: what they said they do
        elif unbacked(copy.headline, mine):
            up["headline"] = f"{copy.cta} tại {copy.brand}"
        if unbacked(copy.closing, mine):
            up["closing"] = f"{copy.cta} tại {copy.brand}."
        if not real.offer and (line := plain_subhead(real)):
            up["subhead"] = line
        elif unbacked(copy.subhead, mine):
            up["subhead"] = f"{copy.brand}."
    if not written:
        if real.offer and "headline" in up and up["headline"].lower().startswith(real.offer.lower().rstrip(".")):
            up["subhead"] = ". ".join(t for t, _ in real.different[:3]) + "." if real.different else plain_subhead(real) or copy.subhead
        elif real.offer:
            up["subhead"] = real.offer[:1].upper() + real.offer[1:]
        if real.different:
            up["story"] = [(t, b) for t, b in real.different]
            up["usp"] = [t for t, _ in real.different][:4]
    return copy.model_copy(update=up)


def apply_brief(copy: PageCopy, brief: dict, scope: str, state: PipelineState | None = None) -> PageCopy:
    """What the user's brief states in their own words replaces the sample copy."""
    up: dict = {}
    if brief.get("brand"):
        up["brand"] = brief["brand"]
        up["footer_line"] = f"© {brief['brand']}. Bảo lưu mọi quyền."
    if brief.get("primary_cta") and not extract_cta(scope):
        up["cta"] = brief["primary_cta"]
    if brief.get("secondary_cta"):
        up["cta_secondary"] = brief["secondary_cta"]
    cats = [c for c in brief.get("categories") or [] if c.strip().lower() not in ("tất cả", "all")]
    items = list(copy.items)
    if brief.get("products"):
        items = [it.model_copy(update={"name": n}) for it, n in zip(items, brief["products"])] + items[len(brief["products"]):]
    if cats:
        up["categories"] = cats
        items = [it.model_copy(update={"category": cats[i % len(cats)]}) for i, it in enumerate(items)]
    up["items"] = items
    if copy.cards and [c.name for c in copy.cards] == [i.name for i in copy.items[:len(copy.cards)]]:
        up["cards"] = items[:len(copy.cards)]
    if brief.get("nav"):
        up["nav"] = brief["nav"]
        if state is not None:  # real pages first, then the user's menu words that lead somewhere
            up["nav_links"] = nav_links(state, brief["nav"])
    if brief.get("usp"):
        up["usp"] = brief["usp"]
        up["announcement"] = " · ".join(brief["usp"][:2])
    if brief.get("quiz_options"):
        up["quiz_options"] = brief["quiz_options"]
    return copy.model_copy(update=up)


def apply_written_copy(copy: PageCopy, written: dict) -> PageCopy:
    """Overlay validated copywriter output on the rule-based copy (prices and facts stay the rules')."""
    updates: dict = {k: written[k] for k in ("eyebrow", "headline", "subhead", "closing", "announcement")
                     if written.get(k)}
    if written.get("brand"):
        updates["brand"] = written["brand"]
        updates["footer_line"] = f"© {written['brand']}. Bảo lưu mọi quyền."
    for pool in ("story", "faqs"):
        if written.get(pool):
            updates[pool] = [tuple(x) for x in written[pool]]
    if pv := written.get("preview"):
        updates.update(preview_nav=pv["nav"], preview_figures=[tuple(x) for x in pv["figures"]],
                       preview_rows=[tuple(x) for x in pv["rows"]])
    if written.get("categories"):
        updates["categories"] = written["categories"]
    for pool in ("items", "cards"):
        if written.get(pool):
            base = getattr(copy, pool)
            updates[pool] = [b.model_copy(update={"name": n, "note": t}) for b, (n, t) in zip(base, written[pool])]
    return copy.model_copy(update=updates)


def pack_preview(copy: PageCopy, pack: dict, state) -> PageCopy:
    """Creative software pages: the app window shows the records of the product the prompt describes (the pack's
    `preview`), not the generic task board. Clone keeps the reference's own content."""
    pv = pack.get("preview")
    if not pv or state.mode == "clone":
        return copy
    return copy.model_copy(update=dict(preview_nav=pv["nav"], preview_figures=[tuple(x) for x in pv["figures"]],
                                       preview_rows=[tuple(x) for x in pv["rows"]]))


def _menu_reaches_pricing() -> None:
    """A "Bảng giá" menu word also leads to the Creative pricing section (creative_sections.price-plans)."""
    from chromaswarm.developer import content
    for n, (pattern, kinds) in enumerate(content._ANCHORS):
        if "plan-cards" in kinds and "price-plans" not in kinds:
            content._ANCHORS[n] = (pattern, ("price-plans", *kinds))


_menu_reaches_pricing()


def chosen_photos_first(copy: PageCopy, state, own: list) -> PageCopy:
    """Photos the user picked in the Creative chat (developer/photo_search.py) open the page, before the bot's or
    stock ones; the user's own uploads still come first. Clone never shows photos its reference did not have."""
    if own or not state.chosen_photos or state.mode == "clone" or state.selected_page == "clone":
        return copy
    chosen = [x["url"] for x in state.chosen_photos]
    return copy.model_copy(update={"images": [*chosen, *[u for u in copy.images if u not in chosen]]})
