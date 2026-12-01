"""Bounded, role-specific design knowledge shared by Creative's model calls.

No vector service or training job: the selected source text is actually sent in
the system prompt. The digest makes a saved direction reproducible and invalidates
it when the knowledge changes. Reference-site observations are guidance, not facts
about the user's business.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "knowledge-base"
FILES = ("CREATIVE_DESIGN_WORKFLOW.md", "FRONTEND_STANDARDS.md",
         "PRACTICAL_UI_NOTES.md", "MODERN_UI_REFERENCES.md")

PROFILES = {
    "chat": (("### 1.2.", "### 2.4.", "## CHƯƠNG 3", "## CHƯƠNG 7"),
             ("### 1.3.", "### 1.4.", "### 4.2.")),
    "brief": (("### 1.2.", "### 1.3."), ("### 1.2.", "### 4.2.")),
    "director": (("### 2.5b.", "### 2.5c.", "### 2.7.", "## CHƯƠNG 3"),
                 ("### 4.2.", "### 4.6.", "### 4.11.", "### 4.12.", "### 5.5.")),
    "philosophy": (("### 2.7.",), ("### 1.2.", "### 4.2.")),
    "copywriter": (("## CHƯƠNG 7",), ("## 6.", "### 4.11.")),
    "critic": (("## CHƯƠNG 3", "### Chấm điểm thẩm mỹ"),
               ("### 4.2.", "### 4.12.", "### 5.5.")),
}


def _sections(text: str, prefixes: tuple[str, ...]) -> list[str]:
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        if not line.startswith(prefixes):
            continue
        level = len(line) - len(line.lstrip("#"))
        end = next((j for j in range(i + 1, len(lines))
                    if lines[j].startswith("#") and len(lines[j]) - len(lines[j].lstrip("#")) <= level), len(lines))
        out.append("\n".join(lines[i:end]).strip())
    return out


def context(role: str, root: Path = ROOT, max_chars: int = 24000) -> str:
    standards, practical = PROFILES[role]
    wanted = ((FILES[0], None), (FILES[1], standards), (FILES[2], practical), (FILES[3], ("## 2.",)))
    blocks = ["# KNOWLEDGE · CREATIVE\nÁp dụng theo vai trò; dữ kiện người dùng và token engine có ưu tiên. "
              "Các ví dụ website là tham khảo thiết kế, không phải dữ kiện của sản phẩm đang làm."]
    for name, prefixes in wanted:
        path = root / name
        if not path.is_file():
            continue
        source = path.read_text(encoding="utf-8")
        for part in ([source] if prefixes is None else _sections(source, prefixes)):
            block = f"\n\n[Nguồn: {name}]\n{part}"
            if sum(map(len, blocks)) + len(block) <= max_chars:
                blocks.append(block)
    return "".join(blocks)


def manifest(root: Path = ROOT) -> dict:
    sources = []
    for name in FILES:
        path = root / name
        if path.is_file():
            sources.append({"file": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    digest = hashlib.sha256(str(sources).encode()).hexdigest()
    return {"method": "runtime-conditioning", "digest": digest, "sources": sources}
