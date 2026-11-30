"""What every page of a generated site shares (developer/site.py): float contact, policy page, SEO files,
owner's order list, VietQR, the catalog's sort and load-more, a hero that is never hidden."""

from chromaswarm.agents.planner import Section
from chromaswarm.developer.content import build_copy
from chromaswarm.developer.nextjs import render_section
from chromaswarm.developer.real_content import parse
from chromaswarm.developer.site import (ADMIN_PAGE_TSX, MIDDLEWARE_TS, POLICY_PAGE_TSX, SiteInfo, bank_code, icon_svg,
                                        site_file, site_info)
from chromaswarm.state_machine.pipeline_state import Domain, PipelineState, Pillars

FORM = {"items": "Sourdough | 85k\nBánh kem | 280k", "contact": "45 Lê Đình Dương, Hải Châu · 6h30–20h · zalo 0905 111 222",
        "social": "facebook.com/bepnhamay\nhttp://evil.example/x", "bank": "Vietcombank | 0123 456 789 | Nguyen Van A",
        "policy": "Giao hàng | Nội thành trong ngày"}


def state(page="landing", form=FORM, routes=None):
    return PipelineState(session_id="s", raw_prompt="mình mở tiệm bánh tên Bếp Nhà Mây", domain=Domain.ECOMMERCE,
                         selected_page=page, page_routes=routes or {"landing": "/"}, pillars=Pillars(scope="mẹ bỉm sữa"),
                         real_content=parse(form).model_dump())


def render(structure, copy, sid="x", page="landing"):
    return render_section(Section(id=sid, name=sid, structure=structure, content=""), copy, page).content


def test_site_info_comes_only_from_what_the_owner_wrote():
    info = SiteInfo(**build_copy(state()).site)
    assert info.name == "Bếp Nhà Mây" and info.description and info.image.startswith("https://images.unsplash.com/")
    assert info.address == "45 Lê Đình Dương, Hải Châu" and info.hours == "6h30–20h"
    assert info.zalo == "0905111222" and "maps/search" in info.map
    assert info.socials == [("Facebook", "https://facebook.com/bepnhamay")]  # an unknown site is dropped
    assert info.bank == {"code": "VCB", "bank": "Vietcombank", "account": "0123456789", "holder": "NGUYEN VAN A"}
    assert info.policy == [("Giao hàng", "Nội thành trong ngày")]
    empty = SiteInfo(**build_copy(state(form={})).site)
    assert not (empty.address or empty.zalo or empty.socials or empty.bank or empty.policy)  # nothing invented
    assert 'export const SITE' in site_file(info).content


def test_unknown_banks_get_no_qr_code():
    assert bank_code("Ngân hàng Techcombank") == "TCB" and bank_code("MB Bank") == "MB" and bank_code("Ngân hàng X") == ""


def test_footer_links_the_map_the_socials_and_the_policy_page():
    copy = build_copy(state())
    footer = render("footer-columns", copy, "site-footer")
    assert "Chỉ đường trên Google Maps" in footer and "https://facebook.com/bepnhamay" in footer and 'target: "_blank"' in footer
    assert ("Chính sách", "/chinh-sach") in copy.footer_links


def test_the_policy_page_says_only_true_things():
    assert "SITE.policy.map" in POLICY_PAGE_TSX and "không bán hay chia sẻ" in POLICY_PAGE_TSX
    assert "đổi trong 7 ngày" not in POLICY_PAGE_TSX.lower()


def test_the_scaffold_ships_seo_files_float_contact_and_the_order_list():
    from tests.test_surfaces import spec_for
    from chromaswarm.engines.presets import Surface
    from chromaswarm.developer.nextjs import scaffold
    files = {f.path: f.content for f in scaffold("Mây", spec_for(Surface.FLAT))}
    for path in ("app/sitemap.ts", "app/robots.ts", "app/not-found.tsx", "app/icon.svg", "app/chinh-sach/page.tsx",
                 "components/FloatContact.tsx", "content/site.ts", "app/quan-ly-don/page.tsx", "middleware.ts"):
        assert path in files, path
    layout = files["app/layout.tsx"]
    assert "openGraph" in layout and "description: SITE.description" in layout and "<FloatContact />" in layout
    assert files["app/icon.svg"].startswith("<svg") and ">M</text>" in files["app/icon.svg"]


def test_the_order_list_is_closed_without_a_password():
    assert "if (!process.env.ADMIN_PASSWORD) notFound();" in ADMIN_PAGE_TSX
    assert 'matcher: ["/quan-ly-don/:path*"]' in MIDDLEWARE_TS and "WWW-Authenticate" in MIDDLEWARE_TS


def test_the_owner_hears_of_a_new_order_on_telegram():
    from chromaswarm.developer.order import ORDER_ROUTE_TS
    assert "TELEGRAM_BOT_TOKEN" in ORDER_ROUTE_TS and "api.telegram.org" in ORDER_ROUTE_TS


def test_checkout_shows_a_vietqr_code_and_never_an_invented_delivery_fee():
    copy = build_copy(state("cart", routes={"landing": "/", "cart": "/cart"}))
    page = render("cart-checkout", copy, "cart", "cart")
    assert "img.vietqr.io/image/${SITE.bank.code}-${SITE.bank.account}" in page and "amount=${paid}" in page
    assert "30000" not in page and "500.000" not in page and "Báo khi xác nhận" in page
    assert "Ví điện tử" not in page  # no wallet the shop never set up


def test_catalog_sort_and_load_more_really_change_the_grid():
    copy = build_copy(state("catalog", routes={"landing": "/", "catalog": "/catalog"}))
    title = render("title-with-count", copy, "catalog-header", "catalog")
    grid = render("sidebar-grid-4", copy, "catalog-body", "catalog")
    more = render("inline-controls", copy, "pagination", "catalog")
    assert 'searchParams.set("xep"' in title and '"catalog:change"' in title
    assert ".sort((a, b)" in grid and ".slice(0, shown)" in grid and '"amount": 85000' in grid
    assert '"catalog:more"' in more and "shown < TOTAL" in more


def test_the_first_screen_is_never_hidden_to_be_revealed():
    from chromaswarm.developer.motion_js import MOTION_TSX
    assert "onScreen" in MOTION_TSX and "!onScreen" in MOTION_TSX


def test_the_site_icon_is_the_brand_initial():
    assert ">B</text>" in icon_svg("Bếp Nhà Mây", "#7c4a2d", "#fff") and 'fill="#7c4a2d"' in icon_svg("x", "#7c4a2d", "#fff")
