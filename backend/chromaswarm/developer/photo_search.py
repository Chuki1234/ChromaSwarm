"""Photos searched on the web from the chat (Studio composer “+” → “Tìm kiếm trên mạng”).

A message sent with web search on that asks about photos ("tìm ảnh hạt cà phê rang") goes to the photo bot instead
of the text search: queries from the user's own words, the free-licence sources of photo_bot.search, one look by the
vision model, then the photos are shown in the chat. The user picks the ones to use; the picks are kept next to the
session (workspaces/<session>/photo_picks.json, never in the graph state directly) and read into each node's copy of
the state like attachments, so they reach the page at the next build or refinement and never resume the graph.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from chromaswarm.agents.llm import LLMError
from chromaswarm.developer.photo_bot import brief_text

log = logging.getLogger(__name__)

MAX_SHOWN = 8
MAX_PICKS = 8
WANTS = re.compile(r"\b(ảnh|hình|hình ảnh|photo|photos|image|images|picture|pictures)\b", re.I)
KEYS = ("url", "thumb", "creator", "license", "source", "needs_credit")

QUERY = """A website owner asks for photos in their own words (Vietnamese). From their request and the project brief,
return JSON only: {"queries": ["<1-3 English words>", ...up to 4, the request's own subject first],
"must_show": "<English, 2-5 words: what the photos must show>", "must_not": "<English: look-alikes to reject>"}
The request wins over the brief when they differ."""

LOOK = """You are a photo editor. The website owner asked: “{ask}”. Numbered candidate photos follow.
Keep a photo only if it clearly shows {must_show}, is NOT {must_not}, has no readable brand logo, watermark or overlaid
text, and is sharp, well lit and professional. Order the kept ones best first. JSON only: {{"keep": [<numbers>], "why": "<short>"}}"""


def wants_photos(text: str) -> bool:
    return bool(WANTS.search(text or ""))


def _clean(photo: dict) -> dict | None:
    url = str(photo.get("url") or "")
    if urlsplit(url).scheme != "https":
        return None
    out = {k: photo.get(k) for k in KEYS}
    out["needs_credit"] = bool(out["needs_credit"])
    return out


def find(bot, state, ask: str) -> tuple[list[dict], str]:
    """Up to MAX_SHOWN photos for what the user asked, approved by the vision model; ([], reason) when none."""
    try:
        plan = bot.text.complete_json(QUERY, json.dumps({"yeu_cau": ask, "du_an": brief_text(state)[:400]}, ensure_ascii=False), max_tokens=300)
        queries = [q for q in plan.get("queries", []) if isinstance(q, str) and q.strip()][:4]
        if not queries:
            return [], "chưa hiểu cần ảnh gì"
        shown = bot.fetch(bot.search(queries))
        if not shown:
            return [], "không tìm thấy ảnh có giấy phép dùng được"
        system = LOOK.format(ask=ask[:200], must_show=plan.get("must_show") or queries[0], must_not=plan.get("must_not") or "an unrelated subject")
        verdict = bot.vision.complete_json(system, "\n".join(f"{i + 1}." for i in range(len(shown))), images=[img for _, img in shown], max_tokens=300)
        keep = verdict.get("keep") if isinstance(verdict, dict) else None
        idx = list(dict.fromkeys(int(k) - 1 for k in keep or [] if isinstance(k, (int, float)) or str(k).isdigit()))
        out = [p for i in idx if 0 <= i < len(shown) and (p := _clean(shown[i][0]))][:MAX_SHOWN]
        log.info("photo search: %d/%d kept for %s", len(out), len(shown), queries)
        return out, "" if out else "ảnh tìm được không đạt (sai chủ đề, có chữ hoặc logo)"
    except (LLMError, ValueError, TypeError, KeyError, AttributeError, httpx.HTTPError) as e:
        log.warning("photo search failed: %s", e)
        return [], "chưa tìm ảnh được lúc này"


class PhotoPicks:
    """The photos the user chose in the chat, kept beside the session."""

    def __init__(self, root: Path, session_id: str):
        self.path = Path(root) / session_id / "photo_picks.json"

    def list(self) -> list[dict]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [p for r in rows if isinstance(r, dict) and (p := _clean(r))][:MAX_PICKS]

    def save(self, photos: list[dict]) -> list[dict]:
        rows = [p for r in photos if isinstance(r, dict) and (p := _clean(r))][:MAX_PICKS]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        return rows


def apply_picks(p, root: Path) -> None:
    """Called on a node copy (like attachments), so a pick never resumes the graph."""
    p.chosen_photos = PhotoPicks(root, p.session_id).list()
