"""A Creative landing gets the parts its kind of site needs (agents/page_needs.py)."""

from chromaswarm.agents.page_needs import missing
from chromaswarm.agents.planner import page_sections
from chromaswarm.developer.content import build_copy
from chromaswarm.developer.nextjs import render_section
from chromaswarm.state_machine.pipeline_state import Domain, Pillars, PipelineState


def state(prompt: str, domain: Domain, **kw) -> PipelineState:
    return PipelineState(session_id="n", raw_prompt=prompt, domain=domain, selected_page="landing", mode="creative",
                         pillars=Pillars(layout="narrative"), **kw)


def test_a_software_page_shows_its_prices_and_what_customers_said():
    st = state("Phần mềm Sổ Nhanh quản lý đơn hàng và kho", Domain.SAAS)
    ids = [s.id for s in page_sections(st)]
    assert ids.index("pricing") < ids.index("testimonials") < ids.index("faq")
    copy = build_copy(st)
    pricing = next(s for s in page_sections(st) if s.id == "pricing")
    tsx = render_section(pricing, copy).content
    assert "199.000₫/tháng" in str(copy.items) and "openOrder(p.name)" in tsx and "plan-choose-" in tsx
    assert ("Bảng giá", "/#pricing") in copy.nav_links and ("Đánh giá", "/#testimonials") in copy.nav_links


def test_nothing_is_added_without_something_true_to_put_in_it():
    real = {"offer": "Sổ Nhanh quản lý kho", "different": [["Quét mã", "bằng điện thoại"]]}
    assert missing([], state("Phần mềm Sổ Nhanh quản lý đơn hàng và kho", Domain.SAAS, real_content=real)) == []
    assert "pricing" not in missing([], state("studio thiết kế", Domain.PORTFOLIO))


def test_clone_pages_are_left_as_read():
    st = state("Phần mềm Sổ Nhanh quản lý đơn hàng và kho", Domain.SAAS)
    st.mode = "clone"
    assert "pricing" not in [s.id for s in page_sections(st)]


def test_software_without_screenshots_lists_its_plans_as_plans_not_on_stock_photos():
    st = state("Phần mềm chấm công và tính lương", Domain.SAAS)
    st.pillars.layout_style = "bento-grid"  # this style shows a product grid; software has no products to photograph
    structures = [s.structure for s in page_sections(st)]
    assert "grid-4" not in structures and structures.count("price-plans") == 1
