"""Creative B3 steps (pillars): the grouped question, revising a pillar, reading the grouped answer.

Kept out of state_machine/graph.py, which Clone shares; graph.py imports these names last and calls them only on
Creative paths. Graph helpers are reached through the module (`_g`) at call time, so the import order is free.
"""

from __future__ import annotations

from chromaswarm.agents.consultant import Question, extract_cta, interpret_surface, surface_question
from chromaswarm.agents.layout_library import layout_options, style_in_text
from chromaswarm.state_machine import graph as _g


GROUP_LABELS = {"theme": "Phong cách", "layout": "Bố cục", "color": "Tông màu nền", "margins": "Độ thoáng",
                "scope": "Khách hàng & nút chính", "surface": "Chất liệu (không bắt buộc)"}


def grouped_question(p, agent, missing: list[str], note: str | None) -> Question:
    """Every pillar still missing in one card: a prompt that said most things is asked the rest once."""
    groups = []
    for key in missing:
        q = agent.pillar_question(key)
        options = q.options + (layout_options(p.domain) if key == "layout" else [])
        text = (f"Mình đã có: “{p.scope_draft}”. Còn thiếu {_g.scope_gap(p.scope_draft)}." if key == "scope" and p.scope_draft else q.text)
        groups.append({"key": key, "label": GROUP_LABELS[key], "text": text, "options": [o.model_dump() for o in options],
                       "free_text": key in ("scope", "color"),
                       "placeholder": (("Ví dụ: Đặt hàng" if p.scope_draft and not extract_cta(p.scope_draft) else
                                        "Ví dụ: dân văn phòng 25-40 tuổi, xem bằng điện thoại" if p.scope_draft else
                                        "Ví dụ: dân văn phòng 25-40 tuổi, xem bằng điện thoại; nút Đặt hàng") if key == "scope"
                                       else "Màu thương hiệu nếu có, ví dụ #7a4a24 hoặc nâu đất" if key == "color" else "")})
    if "theme" in missing and not p.pillars.surface:
        sq = surface_question()
        groups.append({"key": "surface", "label": GROUP_LABELS["surface"], "text": sq.text, "options": [o.model_dump() for o in sq.options],
                       "free_text": False, "placeholder": "", "optional": True})
    names = ", ".join(GROUP_LABELS[k].lower() for k in missing)
    return Question(step="B3", kind="pillars", key="pillars", allow_free_text=True, note=note, groups=groups,
                    text=f"Còn {len(missing)} điều mình chưa biết: {names}. Bạn chọn ở từng mục bên dưới, hoặc trả lời chung một câu trong ô chat.")


def revise_pillar(p, agent, answer: dict) -> dict:
    """Creative chat: change a pillar answered earlier; the pending question stays."""
    target = answer["revise"]
    text = str(answer.get("text") or "")
    value = (style_in_text(text, answering=True) if target == "layout" else None) or agent.interpret(target, text)
    if value is None:
        return {"pipeline": p, "notice": "Mình chưa hiểu rõ điều bạn muốn đổi, bạn nói cụ thể hơn nhé."}
    if target == "layout":
        _g.set_layout(p, value)
    else:
        setattr(p.pillars, target, value)
    if p.can_advance():
        p.advance()
    return {"pipeline": p, "notice": f"Đã đổi {_g.PILLAR_LABELS.get(target, 'đối tượng & CTA')}."}


def answer_pillars(p, agent, reader, missing: list[str], answer) -> dict:
    """The grouped question's answer: picks per pillar ({"pillars": {...}}) or one free message read for all of them.
    What is unclear stays missing and is asked again (decision 8); nothing is guessed."""
    took: list[str] = []
    if isinstance(answer, dict) and isinstance(answer.get("pillars"), dict):
        given = {k: str(v).strip() for k, v in answer["pillars"].items() if str(v or "").strip()}
        if (s := given.get("surface")) and (v := interpret_surface(s)):
            p.pillars.surface = v
        for key in missing:
            raw = given.get(key)
            if not raw:
                continue
            if key == "scope":
                raw = "; ".join(x for x in (p.scope_draft, raw) if x)
            value = (style_in_text(raw, answering=True) if key == "layout" else None) or agent.interpret(key, raw)
            if value is None:
                if key == "scope":
                    p.scope_draft = raw
                continue
            if key == "layout":
                _g.set_layout(p, value)
            else:
                setattr(p.pillars, key, value)
            if key == "scope":
                p.scope_draft = None
            took.append(GROUP_LABELS[key].lower())
    elif isinstance(answer, str) and answer.strip():
        text = answer.strip()
        before = {k: getattr(p.pillars, k) for k in missing}
        brief = reader(text) if reader else None
        if brief is not None:
            _g.prefill_from_brief(p, brief, text)
            if not p.pillars.scope and (brief.audience or brief.primary_cta):
                p.scope_draft = "; ".join(x for x in (p.scope_draft, brief.audience or f"Hành động quan trọng nhất: {brief.primary_cta}") if x)
                if (v := agent.interpret("scope", p.scope_draft)) is not None:
                    p.pillars.scope, p.scope_draft = v, None
        else:  # no prompt reader: each missing pillar from the same words, by the rules
            for key in missing:
                value = (style_in_text(text, answering=True) if key == "layout" else None) or agent.interpret(key, text)
                if value is not None and key != "scope":
                    _g.set_layout(p, value) if key == "layout" else setattr(p.pillars, key, value)
        took = [GROUP_LABELS[k].lower() for k in missing if getattr(p.pillars, k) and getattr(p.pillars, k) != before[k]]
    left = p.pillars.missing()
    if p.can_advance():
        p.advance()
    if not took:
        return {"pipeline": p, "notice": "Mình chưa đọc ra mục nào từ câu trả lời — bạn chọn ở từng mục hoặc nói cụ thể hơn nhé."}
    return {"pipeline": p, "notice": f"Đã ghi {', '.join(took)}." + (f" Còn thiếu: {', '.join(GROUP_LABELS[k].lower() for k in left)}." if left else "")}
