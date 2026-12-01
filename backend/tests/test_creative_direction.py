"""Creative knowledge must reach model calls and change the built page, with the user gate intact."""
import asyncio
import json

import pytest

from chromaswarm.agents.creative_director import CreativeDirector, fallback, input_key, validate
from chromaswarm.agents.knowledge import FILES, PROFILES, context, manifest
from chromaswarm.agents.planner import base_page_sections, page_sections
from chromaswarm.developer.content import build_copy
from chromaswarm.developer.copywriter import copy_key, facts_for
from chromaswarm.developer.nextjs import page_file, render_section
from chromaswarm.state_machine.graph import Deps, PipelineRunner
from chromaswarm.state_machine.pipeline_state import BuildMode, Domain, Pillars, PipelineState, Step
from test_build import FakeBuild, HAPPY, drive


def state():
    return PipelineState(session_id="creative", mode=BuildMode.CREATIVE, domain=Domain.ECOMMERCE,
                         raw_prompt="Nến thơm handmade, khách văn phòng muốn Đặt mua", selected_page="landing",
                         pillars=Pillars(theme="editorial-luxury", layout="visual-first", color="warm-paper",
                                         margins="airy", scope="Khách văn phòng, muốn họ bấm Đặt mua"))


def proposal(p):
    d = fallback(p).model_dump()
    d["concept"] = "Hương nến trong không gian sống; ảnh sản phẩm và câu chữ tiết chế."
    sections = d["sections"]
    hero = next(s for s in sections if s["id"] == "hero")
    hero.update(structure="hero-centered", purpose="Giới thiệu nến và hành động Đặt mua.", motion="none")
    # Product first, then explain it: a real ordering change in the rendered page.
    a, b = next(i for i, s in enumerate(sections) if s["id"] == "collection"), 2
    sections[a], sections[b] = sections[b], sections[a]
    next(s for s in sections if s["id"] == "collection")["surface"] = "alt"
    return d


class Model:
    model = "fake-director"

    def __init__(self, result):
        self.result, self.seen = result, []

    def complete_json(self, system, user, images=None, max_tokens=1500):
        self.seen.append((system, json.loads(user)))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_all_roles_receive_real_source_text_with_bounded_context():
    for role in PROFILES:
        text = context(role)
        assert len(text) <= 24000
        assert all(name in text for name in FILES)
        assert "Bố cục đi từ nội dung" in text
    assert "CHƯƠNG 7" in context("copywriter")
    assert "Phân cấp thị giác" in context("director")
    assert "Ảnh thật là nhân vật chính" in context("critic")


def test_manifest_changes_when_a_source_changes(tmp_path):
    f = tmp_path / FILES[0]
    f.write_text("# Kiến thức\nNội dung đầu.")
    first = manifest(tmp_path)
    f.write_text("# Kiến thức\nNội dung mới.")
    assert first["digest"] != manifest(tmp_path)["digest"]
    assert first["method"] == "runtime-conditioning"


def test_model_decisions_drive_real_components_and_page_order():
    p = state()
    model = Model(proposal(p))
    p.creative_direction = CreativeDirector(model)(p)
    assert p.creative_direction["source"] == "model"
    assert all(name in model.seen[0][0] for name in FILES)
    assert model.seen[0][1]["confirmed_pillars"]["theme"] == "editorial-luxury"
    sections = page_sections(p)
    hero = next(s for s in sections if s.id == "hero")
    assert hero.structure == "hero-centered" and hero.effect is None
    copy = build_copy(p)
    code = render_section(hero, copy).content
    assert 'className="hero-centered"' in code and "s-hero-overlay" not in code
    assert next(s for s in sections if s.id == "collection").surface == "alt"
    ids = [s.id for s in sections]
    assert ids.index("collection") < ids.index("proof-strip")
    code = page_file(sections).content
    assert code.index("<CollectionSection") < code.index("<ProofStripSection")
    assert "Vai trò:" in hero.content
    assert facts_for(p, copy)["huong_thiet_ke"]["concept"] == p.creative_direction["concept"]


@pytest.mark.parametrize("damage", ["unknown", "duplicate", "navigation", "palette-as-layout", "user-order"])
def test_invalid_model_decisions_do_not_reach_the_builder(damage):
    p = state()
    d = proposal(p)
    if damage == "unknown":
        d["sections"][3]["id"] = "invented-section"
    elif damage == "duplicate":
        d["sections"].append(d["sections"][3])
    elif damage == "navigation":
        d["sections"][0], d["sections"][3] = d["sections"][3], d["sections"][0]
    elif damage == "palette-as-layout":
        d["sections"][1]["structure"] = "custom-html"
    else:
        p.brief = {"sections": [{"kind": "hero"}, {"kind": "story"}, {"kind": "metrics"}, {"kind": "collection"}]}
        d = fallback(p).model_dump()
        d["sections"][2], d["sections"][3] = d["sections"][3], d["sections"][2]
    with pytest.raises(ValueError):
        validate(d, p)
    result = CreativeDirector(Model(d))(p)
    assert result["source"] == "rules"
    assert [s["id"] for s in result["sections"]] == [s.id for s in base_page_sections(p)]


def test_provider_failure_is_reported_as_rules_and_user_choices_stay():
    p = state()
    before = p.pillars.model_dump()
    result = CreativeDirector(Model(RuntimeError("offline")))(p)
    assert result["source"] == "rules" and "không phản hồi" in result["notice"]
    assert p.pillars.model_dump() == before


def test_model_must_not_invent_a_parallel_set_of_design_numbers():
    p = state()
    d = proposal(p)
    d["typography"] = "Body 18px, line-height 1.6"
    with pytest.raises(ValueError, match="engine tokens"):
        validate(d, p)
    d = proposal(p)
    d["color"] = "Nút đỏ #ff0000"
    assert CreativeDirector(Model(d))(p)["source"] == "rules"


def test_invalid_proposal_gets_one_repair_with_precise_feedback():
    p = state()
    bad = proposal(p)
    bad["sections"][0]["surface"] = "alt"

    class RepairModel(Model):
        def complete_json(self, system, user, images=None, max_tokens=1500):
            self.seen.append((system, json.loads(user)))
            return bad if len(self.seen) == 1 else proposal(p)

    model = RepairModel(None)
    d = CreativeDirector(model)(p)
    assert d["source"] == "model" and len(model.seen) == 2
    assert "site-header.surface" in model.seen[1][1]["validation_errors"][0]["error"]
    assert model.seen[0][1]["catalogue"][0]["surface_options"] == ["keep"]


def test_new_feedback_invalidates_direction_and_copy():
    p = state()
    k = input_key(p)
    c = copy_key(p)
    p.creative_direction = CreativeDirector()(p)
    assert copy_key(p) != c
    p.plan_feedback.append("Ưu tiên xem sản phẩm trước câu chuyện")
    assert input_key(p) != k


def test_clone_ignores_creative_decisions():
    p = state()
    p.creative_direction = CreativeDirector(Model(proposal(p)))(p)
    p.mode = BuildMode.CLONE
    assert [s.structure for s in page_sections(p)] == [s.structure for s in base_page_sections(p)]


def test_chat_knows_the_current_direction_including_next_page():
    from chromaswarm.main import design_summary
    p = state()
    p.design_md = "# DESIGN\n" + "Thông tin chung " * 100 + "\n## 2. Tokens"
    p.creative_direction = CreativeDirector(Model(proposal(p)))(p)
    summary = design_summary(p)
    assert p.creative_direction["concept"] in summary[:2500]
    assert "hero-centered" in summary[:2500]
    p.selected_page = "home"
    assert "hero-centered" not in design_summary(p)


def test_workflow_saves_direction_waits_for_approval_and_regenerates_feedback(tmp_path):
    calls = []

    def director(p):
        calls.append(input_key(p))
        return CreativeDirector()(p)

    fake = FakeBuild()
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, build=fake, creative_director=director))

    async def go():
        snap = await drive(runner, "direction-gate", HAPPY)
        p = snap["pipeline"]
        assert p.step is Step.B7_APPROVAL and not p.plan_approved and not fake.log
        assert "Hướng thiết kế Creative" in p.design_md
        assert "Lý do thiết kế" in p.plan_md
        assert len(calls) == 1  # B5 and B6 share the same cached direction.
        snap = await runner.answer("direction-gate", {"approve": False, "feedback": "tông tối"})
        assert snap["pipeline"].step is Step.B7_APPROVAL and len(calls) == 2
        return await runner.answer("direction-gate", {"approve": True})

    snap = asyncio.run(go())
    assert snap["pipeline"].step is Step.B12_HANDOVER
    out = tmp_path / "direction-gate" / "artifacts"
    assert (out / "CREATIVE_DIRECTION.md").exists()
    saved = json.loads((out / "creative-direction.json").read_text())
    assert saved["knowledge"]["sources"] and saved["source"] == "rules"
