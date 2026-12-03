"""What every page of a generated site shares, besides its sections (Level 2: a site a shop can open).

`content/site.ts` (`SITE`) is rewritten on every page build, like routes.ts and order.ts: the name and
description for search engines and link previews, the photo shown when the link is shared on Zalo /
Facebook, and the owner's own channels taken from what they typed at B4 (contact line, social links,
bank account, delivery / return policy). Nothing here is invented: an empty field stays empty and the
part that needs it is not shown.

Static files (scaffold):
- `components/FloatContact.tsx`: on phones, a Zalo / call button that stays in reach while scrolling.
- `app/chinh-sach/page.tsx`: how the site handles the visitor's details (true for every generated site:
  the forms store name, phone and email in data/orders.jsonl to answer the order), plus the owner's own
  delivery / return policy when they wrote one.
- `app/not-found.tsx`, `app/sitemap.ts`, `app/robots.ts`, `app/icon.svg` (brand initial in the action colour).
- `app/quan-ly-don/page.tsx` + `middleware.ts`: the owner reads the orders behind a password
  (`ADMIN_PASSWORD`, Basic auth); without that variable the page does not exist (404).
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel

# Bank names people write -> the short code img.vietqr.io takes. Unknown bank: the account is shown as
# text, never a QR code that might point at another bank.
VIETQR_BANKS = {
    "vietcombank": "VCB", "vcb": "VCB", "techcombank": "TCB", "tcb": "TCB", "mbbank": "MB", "mb bank": "MB", "mb": "MB",
    "bidv": "BIDV", "vietinbank": "ICB", "viettinbank": "ICB", "agribank": "VBA", "acb": "ACB", "vpbank": "VPB",
    "tpbank": "TPB", "sacombank": "STB", "vib": "VIB", "hdbank": "HDB", "shb": "SHB", "ocb": "OCB", "msb": "MSB",
    "seabank": "SEAB", "eximbank": "EIB", "nam a bank": "NAB", "namabank": "NAB", "bac a bank": "BAB",
    "lpbank": "LPB", "lienvietpostbank": "LPB", "cake": "CAKE", "timo": "TIMO", "vietbank": "VIETBANK",
    "pvcombank": "PVCB", "kienlongbank": "KLB", "abbank": "ABB", "scb": "SCB", "baovietbank": "BVB",
}
_HOURS = re.compile(r"\d{1,2}\s*(?:h(?![^\W\d_])|giờ|:\d{2})|thứ|chủ nhật|mở cửa|t2|cn\b", re.I)
_PHONE = re.compile(r"(?<!\d)(?:\+?84|0)[\s.\-]?(?:\d[\s.\-]?){8,9}\d(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_NETWORK = {"facebook": "Facebook", "fb": "Facebook", "instagram": "Instagram", "tiktok": "TikTok", "youtube": "YouTube",
            "zalo": "Zalo", "shopee": "Shopee", "threads": "Threads"}


class SiteInfo(BaseModel):
    name: str
    description: str = ""
    image: str = ""  # shared-link photo: the hero photo
    logo: str = ""
    address: str = ""
    hours: str = ""
    map: str = ""  # Google Maps search link for the address (a link, nothing embedded or scraped)
    phone: str = ""
    zalo: str = ""
    email: str = ""
    socials: list[tuple[str, str]] = []  # (network, url)
    bank: dict = {}  # {"code", "bank", "account", "holder"}; code "" = unknown bank, no QR
    policy: list[tuple[str, str]] = []
    lang: str = "vi"
    place: str = ""  # ward / city from the owner's address, shown on the hero photo
    notes: list[str] = []  # up to three short true facts under the hero


def _address_and_hours(contact: str) -> tuple[str, str]:
    address = hours = ""
    for part in re.split(r"\s+[·|•]\s+|\n", contact or ""):
        part = part.strip(" ,;")
        if not part or _EMAIL.search(part) or _PHONE.search(part) or "http" in part or "zalo" in part.lower():
            continue
        if _HOURS.search(part) and not hours:
            hours = part
        elif not address and len(part) > 8 and re.search(r"\d|đường|phố|quận|phường|tp\b", part, re.I):
            address = part
    return address, hours


def bank_code(name: str) -> str:
    key = re.sub(r"\s+", " ", (name or "").lower().replace("ngân hàng", "")).strip()
    return VIETQR_BANKS.get(key) or VIETQR_BANKS.get(key.replace(" ", ""), "")


def site_info(copy, real: dict | None) -> SiteInfo:
    """From the page copy and the B4 answer (`state.real_content`)."""
    from chromaswarm.developer.order import channels  # local: order imports nothing from here
    from urllib.parse import quote
    real = real or {}
    contact = str(real.get("contact") or copy.contact or "")
    address, hours = _address_and_hours(contact)
    ch = channels(contact)
    bank = real.get("bank")
    desc = " ".join(f"{copy.headline}. {copy.subhead}".split())
    return SiteInfo(
        name=copy.brand, description=desc[:160], image=copy.images[0] if copy.images else "", logo=copy.logo or "",
        address=address, hours=hours,
        map=f"https://www.google.com/maps/search/?api=1&query={quote(address)}" if address else "",
        phone=ch.phone, zalo=ch.zalo, email=ch.email,
        socials=[(_NETWORK.get(re.match(r"https://(?:www\.)?(\w+)", u).group(1).lower(), "Trang"), u)
                 for u in real.get("social") or [] if re.match(r"https://(?:www\.)?\w+", u)],
        bank={"code": bank_code(bank[0]), "bank": bank[0], "account": bank[1], "holder": bank[2]} if bank else {},
        policy=[tuple(x) for x in real.get("policy") or []], lang=copy.lang,
        place=", ".join(x.strip() for x in address.split(",")[-2:]) if address.count(",") >= 1 else "",
        notes=[t for t, _ in (real.get("different") or []) if len(t) <= 28][:3] or ([f"Mở cửa {hours}"] if hours else []),
    )


def site_file(info: SiteInfo):
    from chromaswarm.developer.nextjs import WorkspaceFile  # local: nextjs imports this module
    data = info.model_dump()
    return WorkspaceFile(path="content/site.ts", content=(
        "// THÔNG TIN CHUNG CỦA TRANG — tên, mô tả khi chia sẻ link, liên hệ, mạng xã hội, tài khoản nhận chuyển khoản.\n"
        "// ChromaSwarm ghi lại file này mỗi lần dựng trang; sửa trực tiếp ở đây nếu cần.\n"
        "type Site = { name: string; description: string; image: string; logo: string; address: string; hours: string; map: string;\n"
        "  phone: string; zalo: string; email: string; socials: [string, string][]; policy: [string, string][]; lang: string;\n"
        "  place: string; notes: string[];\n"
        "  bank: { code?: string; bank?: string; account?: string; holder?: string } };\n"
        f"export const SITE: Site = {json.dumps(data, ensure_ascii=False, indent=2)};\n"))


def icon_svg(name: str, color: str, fg: str, mark: str = "") -> str:
    from chromaswarm.developer.icons import paths
    if d := paths(mark):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="32" fill="{color}"/>'
                f'<g transform="translate(14 14) scale(1.5)" fill="none" stroke="{fg}" stroke-width="1.6" stroke-linecap="round" '
                f'stroke-linejoin="round"><path d="{d}"/></g></svg>\n')
    letter = (name.strip()[:1] or "•").upper()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="{color}"/>'
            f'<text x="32" y="43" font-family="Georgia, serif" font-size="34" text-anchor="middle" fill="{fg}">'
            f'{letter.replace("&", "&amp;").replace("<", "&lt;")}</text></svg>\n')


FLOAT_TSX = r'''"use client";

import { useEffect, useState } from "react";
import { SITE } from "@/content/site";

/** Phones: the shop's Zalo and phone stay in reach while the visitor scrolls (hidden from 1024px up).
 * They step aside once the footer is on screen: it lists the same channels, and its form must not be covered. */
export function FloatContact() {
  const [footer, setFooter] = useState(false);
  useEffect(() => {
    const el = document.querySelector("footer");
    if (!el || !("IntersectionObserver" in window)) return;
    const io = new IntersectionObserver(([e]) => setFooter(e.isIntersecting), { threshold: 0 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  if (!SITE.zalo && !SITE.phone) return null;
  const en = SITE.lang !== "vi";
  return (
    <div className={footer ? "float-contact is-away" : "float-contact"} role="complementary" aria-label={en ? "Quick contact" : "Liên hệ nhanh"}>
      {SITE.zalo && (
        <a href={`https://zalo.me/${SITE.zalo}`} target="_blank" rel="noopener" className="float-btn float-zalo"
          data-swarm-id="float-zalo" data-swarm-role="link">Zalo</a>
      )}
      {SITE.phone && (
        <a href={`tel:${SITE.phone}`} className="float-btn" aria-label={`${en ? "Call" : "Gọi"} ${SITE.phone}`} data-swarm-id="float-call" data-swarm-role="link">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
            <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" />
          </svg>
          {en ? "Call" : "Gọi"}
        </a>
      )}
    </div>
  );
}
'''

POLICY_PAGE_TSX = r'''import type { Metadata } from "next";
import { SITE } from "@/content/site";

export const metadata: Metadata = { title: `Chính sách · ${SITE.name}` };

export default function Policy() {
  return (
    <main className="s policy-page">
      <div className="container policy">
        <a href="/" className="link-arrow">← {SITE.name}</a>
        <h1 className="t-h1">Chính sách</h1>
        {SITE.policy.map(([title, text]) => (
          <section key={title} className="stack"><h2 className="t-h3">{title}</h2><p className="t-body">{text}</p></section>
        ))}
        <section className="stack" id="bao-mat">
          <h2 className="t-h3">Thông tin của bạn</h2>
          <p className="t-body">Khi bạn đặt hàng, đặt lịch hoặc gửi lời nhắn, trang lưu họ tên, số điện thoại hoặc email và nội dung bạn
            ghi để {SITE.name} liên hệ xác nhận. Thông tin chỉ dùng cho việc đó, không bán hay chia sẻ cho bên khác.</p>
          <p className="t-body">Muốn xem, sửa hoặc xoá thông tin đã gửi, bạn liên hệ{" "}
            {SITE.phone ? <a href={`tel:${SITE.phone}`}>{SITE.phone}</a> : SITE.email ? <a href={`mailto:${SITE.email}`}>{SITE.email}</a> : "cửa hàng"}.</p>
        </section>
      </div>
    </main>
  );
}
'''

NOT_FOUND_TSX = r'''import { SITE } from "@/content/site";

export default function NotFound() {
  return (
    <main className="s not-found">
      <div className="container stack">
        <p className="eyebrow">404</p>
        <h1 className="t-h1">Không tìm thấy trang này</h1>
        <p className="t-lead muted">Link có thể đã cũ hoặc gõ nhầm. Bạn quay về trang chủ của {SITE.name} nhé.</p>
        <div className="row"><a href="/" className="btn btn-primary">Về trang chủ</a>
          {SITE.zalo && <a href={`https://zalo.me/${SITE.zalo}`} className="link-arrow">Nhắn Zalo cho cửa hàng <span aria-hidden>→</span></a>}</div>
      </div>
    </main>
  );
}
'''

SITEMAP_TS = r'''import type { MetadataRoute } from "next";
import { ROUTES } from "@/content/routes";

const BASE = process.env.SITE_URL || "http://localhost:3000";

/** Every built page (content/routes.ts) and the policy page, for search engines. */
export default function sitemap(): MetadataRoute.Sitemap {
  const paths = Array.from(new Set(["/", ...Object.values(ROUTES), "/chinh-sach"]));
  return paths.map((p) => ({ url: new URL(p, BASE).toString(), lastModified: new Date() }));
}
'''

ROBOTS_TS = r'''import type { MetadataRoute } from "next";

const BASE = process.env.SITE_URL || "http://localhost:3000";

export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", allow: "/", disallow: ["/quan-ly-don", "/api/"] }, sitemap: `${BASE}/sitemap.xml` };
}
'''

# The owner's order list. Basic auth in middleware.ts; the page itself also refuses without ADMIN_PASSWORD.
ADMIN_PAGE_TSX = r'''import { readFile } from "node:fs/promises";
import { notFound } from "next/navigation";

export const dynamic = "force-dynamic";
export const metadata = { title: "Đơn đã nhận", robots: { index: false } };

type Order = { id: string; at: string; source: string; item?: string; qty?: number; lines?: { name: string; qty: number }[];
  date?: string; time?: string; name?: string; contact?: string; address?: string; note?: string; pay?: string };

const KIND: Record<string, string> = { order: "Đặt hàng", checkout: "Giỏ hàng", booking: "Đặt lịch", contact: "Lời nhắn", newsletter: "Nhận tin" };

export default async function Orders() {
  if (!process.env.ADMIN_PASSWORD) notFound();
  let rows: Order[] = [];
  try {
    rows = (await readFile("data/orders.jsonl", "utf8")).split("\n").filter(Boolean).map((l) => JSON.parse(l)).reverse();
  } catch {
    rows = [];
  }
  return (
    <main className="s admin">
      <div className="container stack">
        <h1 className="t-h2">Đơn đã nhận <span className="t-body muted">{rows.length}</span></h1>
        {rows.length === 0 && <p className="t-body muted">Chưa có đơn nào.</p>}
        <ol className="admin-list">
          {rows.map((o) => (
            <li key={o.id} className="admin-row">
              <p className="t-caption muted">{new Date(o.at).toLocaleString("vi-VN")} · {KIND[o.source] ?? o.source} · #{o.id}</p>
              <p className="t-body"><strong>{o.name || o.contact}</strong>{o.name && o.contact ? ` · ${o.contact}` : ""}</p>
              {(o.item || o.lines?.length) && <p className="t-body">{o.item ? `${o.item} × ${o.qty ?? 1}` : o.lines!.map((l) => `${l.name} × ${l.qty}`).join(", ")}</p>}
              {(o.date || o.address || o.pay) && <p className="t-body muted">{[o.date && `${o.date} ${o.time ?? ""}`, o.address, o.pay].filter(Boolean).join(" · ")}</p>}
              {o.note && <p className="t-body muted">“{o.note}”</p>}
            </li>
          ))}
        </ol>
      </div>
    </main>
  );
}
'''

MIDDLEWARE_TS = r'''import { NextResponse, type NextRequest } from "next/server";

/** /quan-ly-don asks for the owner's password (ADMIN_PASSWORD in .env.local); without it the page is a 404. */
export function middleware(req: NextRequest) {
  const pw = process.env.ADMIN_PASSWORD;
  if (!pw) return NextResponse.next();
  const auth = req.headers.get("authorization") || "";
  const [scheme, value] = auth.split(" ");
  if (scheme === "Basic" && value) {
    const [, given] = atob(value).split(":");
    if (given === pw) return NextResponse.next();
  }
  return new NextResponse("Cần mật khẩu", { status: 401, headers: { "WWW-Authenticate": 'Basic realm="Quan ly don"' } });
}

export const config = { matcher: ["/quan-ly-don/:path*"] };
'''

SITE_CSS = """
.float-contact { position: fixed; right: 16px; bottom: calc(16px + env(safe-area-inset-bottom)); z-index: 40;
  display: flex; flex-direction: column; gap: 8px; }
.float-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-width: 56px; min-height: 48px;
  padding: 0 16px; border-radius: 999px; background: var(--action); color: var(--action-fg); font-weight: 600;
  text-decoration: none; box-shadow: 0 8px 24px color-mix(in srgb, var(--text-primary) 22%, transparent); }
.float-zalo { background: #0068ff; color: #fff; }
@media (min-width: 1024px) { .float-contact { display: none; } }
.float-contact { transition: opacity 200ms ease, transform 200ms ease; }
.float-contact.is-away { opacity: 0; transform: translateY(16px); pointer-events: none; }
.footer-social { display: flex; flex-wrap: wrap; gap: 16px; }
.policy { max-width: 72ch; display: flex; flex-direction: column; gap: 32px; }
.not-found .container { min-height: 60vh; justify-content: center; }
.admin-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.admin-row { padding: 16px 0; border-bottom: 1px solid var(--border-subtle); display: flex; flex-direction: column; gap: 4px; }
.pay-qr { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; }
.pay-qr img { width: 220px; height: auto; border-radius: var(--radius-md); background: #fff; }
"""
