"""The site's own drawings (Creative): one line-icon set, a logo mark for a brand without a logo, icons by meaning.

Drawn here as plain SVG paths on a 24px grid (1.5px strokes, currentColor), so they follow the palette and need no
package. They stand for something concrete — what the business sells (the mark), a contact, an hour, a delivery,
a step — and are never put in front of headings (QA slop-4). An uploaded logo always replaces the mark.
"""

from __future__ import annotations

import re

from chromaswarm.agents.consultant import fold

ICONS: dict[str, str] = {
    # what a business sells (also the logo marks)
    "bean": "M7.5 18.5c-3-3-2.6-8.300.6-11.5s8.200-3.400 10.400-1.200 2 7.200-1.200 10.400-7.800 3.900-9.800 2.300Z M8 18c1.500-4.500 6.500-4.500 9.500-12",
    "cup": "M5 8h11v6a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5V8Z M16 9.500h1.500a2.500 2.500 0 0 1 0 5H16 M8.500 2.500c-.8 1 .8 1.800 0 3 M12.500 2.500c-.8 1 .8 1.800 0 3",
    "bread": "M4.500 10a3.500 3.500 0 0 1 3.500-4h8a3.500 3.500 0 0 1 3.500 4c0 1-.5 1.700-1.500 2.200V18a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1v-5.800c-1-.5-1.500-1.200-1.500-2.200Z M9.500 10.500v4 M14.500 10.500v4",
    "cake": "M4 20h16v-6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v6Z M4 16c2 0 2 1.500 4 1.500S10 16 12 16s2 1.500 4 1.500 2-1.500 4-1.500 M12 12V8 M12 5.500c1-1 .6-2 0-3-.6 1-1 2 0 3Z",
    "bowl": "M3.500 11h17a8.500 8.500 0 0 1-5.500 8h-6a8.500 8.500 0 0 1-5.500-8Z M8 8c0-1.500 1-1.500 1-3 M12.500 8c0-1.500 1-1.500 1-3",
    "leaf": "M5 19c0-8 5-13 14-14 .5 9-4 14.500-11 14-1.200 0-2.200-.3-3-1 M5 20c2-5 5.500-8 9.500-10",
    "flower": "M12 14.200a2.200 2.200 0 1 0 0-4.400 2.200 2.200 0 0 0 0 4.400Z M12 9.800c-2-2.500-1.500-6 0-6.800 1.500.8 2 4.300 0 6.800Z M12 14.200c2 2.500 1.500 6 0 6.800-1.500-.8-2-4.300 0-6.800Z M9.800 12c-2.500 2-6 1.500-6.800 0 .8-1.500 4.300-2 6.800 0Z M14.200 12c2.500-2 6-1.500 6.800 0-.8 1.500-4.300 2-6.800 0Z",
    "lotus": "M12 19c-4 0-8-2.500-9-7 2.500-.5 4.500 0 6 1.500 M12 19c4 0 8-2.500 9-7-2.500-.5-4.500 0-6 1.500 M12 19c-3-2.500-4-8 0-13 4 5 3 10.500 0 13Z",
    "tooth": "M7.500 4c2 0 3 1 4.500 1s2.500-1 4.500-1c2.500 0 4 2 4 4.500 0 3-1.700 4-2.200 7-.4 2.500-.8 4.500-2 4.500-1.800 0-1.500-5-4.300-5s-2.500 5-4.300 5c-1.200 0-1.600-2-2-4.500-.5-3-2.200-4-2.200-7C3.500 6 5 4 7.500 4Z",
    "scissors": "M6.500 8.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5Z M6.500 20.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5Z M8.500 7.500 20 17.500 M8.500 16.500 20 6.500",
    "shirt": "M8.500 4 4 6.500l1.500 4L8 9.500V20h8V9.500l2.500 1 1.500-4L15.500 4a3.500 3.500 0 0 1-7 0Z",
    "sofa": "M5 11V8.500A2.500 2.500 0 0 1 7.500 6h9A2.500 2.500 0 0 1 19 8.500V11 M3 13a2 2 0 0 1 4 0v2h10v-2a2 2 0 0 1 4 0v4.500H3V13Z M5.500 17.500V20 M18.500 17.500V20",
    "drop": "M12 3.500c3.500 4 5.500 6.800 5.500 10a5.500 5.500 0 0 1-11 0c0-3.200 2-6 5.500-10Z M9.500 14a2.500 2.500 0 0 0 2 2.500",
    "gem": "M6.500 5h11L21 9.500 12 20 3 9.500 6.500 5Z M3 9.500h18 M9 9.500 12 20l3-10.500L12 5 9 9.500Z",
    "flame": "M12 21a6 6 0 0 1-6-6c0-3.500 3-5 3.500-9 3 1 4 3.500 4 5.500 1-.5 1.500-1.500 1.500-2.500 2 1.500 3 3.500 3 6a6 6 0 0 1-6 6Z",
    "dumbbell": "M3 10v4 M6 7.500v9 M18 7.500v9 M21 10v4 M6 12h12",
    "book": "M12 6.500C10 5 7 4.500 4 5v13.500c3-.5 6 0 8 1.500 2-1.500 5-2 8-1.500V5c-3-.5-6 0-8 1.500Z M12 6.500V20",
    "bed": "M3 19v-9 M3 15.500h18V19 M21 15.500V13a3 3 0 0 0-3-3h-7v5.500 M7 12.500a1.500 1.500 0 1 0 0-3 1.500 1.500 0 0 0 0 3Z",
    "house": "M4 11 12 4l8 7 M6 9.500V20h12V9.500 M10 20v-6h4v6",
    "camera": "M4 8h3.500L9 5.500h6L16.500 8H20v11H4V8Z M12 16.500a3.200 3.200 0 1 0 0-6.400 3.200 3.200 0 0 0 0 6.400Z",
    "board": "M4 5h16v14H4V5Z M9.300 5v14 M14.600 5v14 M6 9h1.500 M11 9h2 M11 12h2 M16.500 9h1.500",
    "box": "M4 8 12 4l8 4v8l-8 4-8-4V8Z M4 8l8 4 8-4 M12 12v8",
    "headphones": "M4 15v-2a8 8 0 0 1 16 0v2 M4 14.500h3V20H5.500A1.500 1.500 0 0 1 4 18.500v-4Z M20 14.500h-3V20h1.500a1.500 1.500 0 0 0 1.500-1.500v-4Z",
    "laptop": "M6 5h12v10H6V5Z M3 18.500h18",
    "pen": "M4 20l1-4.500L16 4.500l3.500 3.500L8.500 19 4 20Z M14 6.500l3.500 3.500",
    "paw": "M12 13c2.500 0 5 2.500 5 5 0 1.500-1.200 2.200-2.500 2-1-.2-1.600-.5-2.500-.5s-1.500.3-2.500.5C8.200 20.200 7 19.500 7 18c0-2.500 2.500-5 5-5Z M6 12.500a1.300 1.800 0 1 0 0-3.600 1.300 1.800 0 0 0 0 3.600Z M18 12.500a1.300 1.800 0 1 0 0-3.600 1.300 1.800 0 0 0 0 3.600Z M9.500 8.800a1.400 2 0 1 0 0-4 1.400 2 0 0 0 0 4Z M14.500 8.800a1.400 2 0 1 0 0-4 1.400 2 0 0 0 0 4Z",
    # meanings: facts, steps, contact
    "phone": "M6 3.500h3l1.500 4.500-2 1.500a11 11 0 0 0 6 6l1.500-2 4.500 1.500v3a2 2 0 0 1-2 2C11 20 4 13 4 5.500a2 2 0 0 1 2-2Z",
    "chat": "M4 5h16v11H11l-4.500 4v-4H4V5Z M8 9.500h8 M8 12.500h5",
    "mail": "M3.500 6h17v12h-17V6Z M3.500 7l8.500 6.500L20.500 7",
    "pin": "M12 21c-4-4.500-6.500-7.700-6.500-11a6.500 6.500 0 0 1 13 0c0 3.300-2.500 6.500-6.500 11Z M12 12.300a2.300 2.300 0 1 0 0-4.600 2.300 2.300 0 0 0 0 4.600Z",
    "clock": "M12 20.500a8.500 8.500 0 1 0 0-17 8.500 8.500 0 0 0 0 17Z M12 7.500V12l3 2",
    "calendar": "M4.500 6h15v14h-15V6Z M4.500 10h15 M8.500 3.500V7 M15.500 3.500V7 M9 14.500l2 2 4-3.500",
    "truck": "M3 6.500h11v10H3v-10Z M14 10h4l3 3.500v3h-7V10Z M7 19a1.800 1.800 0 1 0 0-3.600A1.800 1.800 0 0 0 7 19Z M17.500 19a1.800 1.800 0 1 0 0-3.600 1.800 1.800 0 0 0 0 3.600Z",
    "return": "M4.500 9h10a5 5 0 0 1 0 10H9 M8 5.500 4.500 9 8 12.500",
    "tag": "M4 4.500h8l8 8-7.500 7.500-8.500-8.500v-7Z M8.500 8.800h.01",
    "grind": "M7 4h10l-1.500 6h-7L7 4Z M8.500 10v10h7V10 M12 4V2.500 M8.500 15h7",
    "shield": "M12 3.500 19 6v5.500c0 4.500-3 7.500-7 9-4-1.500-7-4.500-7-9V6l7-2.500Z M9 12l2.200 2.200L15 10",
    "bell": "M6 16.500V11a6 6 0 0 1 12 0v5.500l1.500 1.500h-15L6 16.500Z M10 20.500h4",
    "scan": "M4 8V4h4 M16 4h4v4 M20 16v4h-4 M8 20H4v-4 M4 12h16",
    "people": "M9 11.500a3.200 3.200 0 1 0 0-6.400 3.200 3.200 0 0 0 0 6.400Z M3 19.500c0-3.300 2.700-5.500 6-5.500s6 2.200 6 5.500 M16 5.500a3 3 0 0 1 0 5.800 M17.500 14.300c2.200.6 3.500 2.500 3.500 5.200",
    "wallet": "M4 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4V7Z M4 7l10-3v3 M16 13.500h.01",
    "check": "M12 20.500a8.500 8.500 0 1 0 0-17 8.500 8.500 0 0 0 0 17Z M8.500 12.200l2.500 2.500 4.500-5",
}
ICONS = {k: re.sub(r"(\.\d*?[1-9])0+(?=\D|$)|\.0+(?=\D|$)", r"\1", v) for k, v in ICONS.items()}

# What a business sells -> its mark, first match wins (accent-folded words).
_MARKS: list[tuple[str, str]] = [
    ("bean", r"ca phe|coffee|rang xay|cafe hat"), ("cup", r"tra\b|tra sua|matcha|quan nuoc|cafe"), ("cake", r"banh kem|banh sinh nhat"),
    ("bread", r"banh mi|tiem banh|banh\b|bakery"), ("flower", r"\bhoa\b|dien hoa|florist"), ("leaf", r"cay canh|cay\b|rau|nong san|huu co|thuc vat"),
    ("tooth", r"\brang\b(?:\W+\w+){0,3}?\W+(?:ham|kham|nha khoa|mieng)\b|nha khoa|phong kham rang|kham rang|nieng rang"), ("lotus", r"\bspa\b|massage|duong sinh|yoga|thien"),
    ("scissors", r"cat toc|lam toc|\btoc\b|barber|salon"), ("drop", r"my pham|skincare|serum|cham soc da|nail"), ("gem", r"trang suc|nhan cuoi|day chuyen"),
    ("flame", r"\bnen\b|nen thom|candle"), ("shirt", r"thoi trang|quan ao|\bao\b|vay\b|giay\b|sneaker"), ("sofa", r"noi that|ban ghe|sofa|go soi"),
    ("bowl", r"nha hang|quan an|mon an|am thuc|bun|pho\b|com\b"), ("dumbbell", r"\bgym\b|fitness|the hinh"), ("book", r"khoa hoc|lop hoc|luyen thi|tieng anh|trung tam"),
    ("bed", r"khach san|homestay|resort|phong nghi"), ("house", r"bat dong san|can ho|nha dat"), ("camera", r"chup anh|nhiep anh"),
    ("headphones", r"tai nghe|\bloa\b|am thanh"), ("paw", r"thu cung|cho meo|pet\b"), ("box", r"\bkho\b|ton kho|van chuyen|giao hang"),
    ("board", r"phan mem|quan ly|ung dung|saas|app\b"), ("laptop", r"may tinh|laptop|cong nghe"), ("pen", r"portfolio|thiet ke|studio|freelance"),
]
# What a line says -> its icon.
_MEANINGS: list[tuple[str, str]] = [
    ("phone", r"hotline|dien thoai|^0\d{8,}|^0\d{3} "), ("chat", r"zalo|nhan tin|tu van|ho tro"), ("mail", r"email|@|thu dien tu"),
    ("clock", r"gio mo cua|\d+h\b|\d+h\d|phut|gio\b|mo cua"), ("return", r"doi hang|doi tra|doi cay|hoan|doi lich|tra hang|doi\b"),
    ("truck", r"giao hang|giao tan|van chuyen|ship|gui toi|giao\b"), ("calendar", r"dat lich|rang theo don|theo don|hen|lich\b|ngay\b.*(?:don|dat)|moi tuan|thu (?:hai|tu|nam|sau)"),
    ("grind", r"xay\b"), ("tag", r"ghi ngay|nhan mac|ghi ro|thanh phan|gia\b|bang gia"), ("scan", r"quet|ma vach"), ("bell", r"nhac|thong bao|sap het"),
    ("people", r"nhom|khach|nguoi|doi ngu"), ("wallet", r"thanh toan|phi\b|mien phi|dung thu|the\b"), ("shield", r"bao mat|an toan|bao hanh"),
    ("pin", r"duong|quan\b|phuong|thanh pho|tp\b|da lat|ha noi|hue\b|da nang|dia chi|chi duong"), ("leaf", r"tuoi|tu nhien|nguyen lieu"), ("box", r"dong hop|dong goi|goi\b|hop\b"),
]


def mark_for(text: str) -> str:
    """The icon standing for what the business sells; "" when nothing in its words says it (the initial is used)."""
    t = fold(text or "")
    return next((icon for icon, words in _MARKS if re.search(words, t)), "")


def meaning(text: str, default: str = "check") -> str:
    if re.search(r"\bgọi\b", (text or "").lower()):  # folded, "gọi" (call) reads like "gói" (a pack)
        return "phone"
    t = fold(text or "")
    return next((icon for icon, words in _MEANINGS if re.search(words, t)), default)


def distinct(texts: list[str]) -> list[str]:
    """One icon per line, none twice in a row of them (two identical drawings say nothing)."""
    out: list[str] = []
    spare = [k for k in ("check", "tag", "box", "shield", "people")]
    for t in texts:
        icon = meaning(t)
        if icon in out:
            icon = next((s for s in spare if s not in out), icon)
        out.append(icon)
    return out


def paths(name: str) -> str:
    return ICONS.get(name, "")


def icon_tsx() -> str:
    import json
    return ('type Props = { name: string; size?: number; className?: string };\n\n'
            '// Line icons drawn for this site (24px grid, currentColor). Decorative: the words beside them say the same.\n'
            f'const PATHS: Record<string, string> = {json.dumps(ICONS, indent=2)};\n\n'
            'export function Icon({ name, size = 24, className = "icon" }: Props) {\n'
            '  if (!PATHS[name]) return null;\n'
            '  return (\n'
            '    <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"\n'
            '      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>\n'
            '  );\n}\n')


ICON_CSS = """
/* Line icons and the drawn logo mark (components/Icon.tsx) */
.icon { flex: none; display: block; }
.brand-mark { flex: none; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 9999px; background: var(--action); color: var(--action-fg); }
.nav-logo:has(.brand-mark), .brand-line { display: inline-flex; align-items: center; gap: 12px; }
.icon-chip { display: grid; place-items: center; width: 48px; height: 48px; border-radius: var(--radius-md); background: color-mix(in srgb, var(--accent) 12%, var(--bg-elevated)); color: var(--action-ink); }
.metric .icon { color: var(--action-ink); margin-bottom: 12px; }
.footer-contact li { gap: 12px; }
.footer-contact .icon { color: var(--text-secondary); }
.hero-notes { list-style: none; margin: 8px 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 8px 24px; }
.hero-notes li { display: inline-flex; align-items: center; gap: 8px; color: var(--text-secondary); font-size: var(--text-caption); }
.hero-notes .icon { color: var(--action-ink); }
.hero-figure { position: relative; margin: 0; }
.hero-figure figcaption { position: absolute; left: 16px; bottom: 16px; display: inline-flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: var(--radius-sm);
  background: var(--bg-elevated); color: var(--text-primary); font-size: var(--text-caption); font-weight: 600; }
.s-story { background: color-mix(in srgb, var(--accent) 7%, var(--bg-primary)); }
.s-story .z-item { border-top: 0; padding-top: 0; }
.s-story .story-head { margin-bottom: 40px; }
"""
