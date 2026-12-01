"""Web search mode of the Studio composer (“+” → “Tìm kiếm trên mạng”).

A message sent with web search on is a question for Chroma, answered from current web
results with its sources. It never answers the pipeline's pending question, approves
anything or changes the plan: the graph is not resumed (decisions 2 and 8 untouched).

Search runs through OpenRouter's `openrouter:web_search` server tool with
`tool_choice: "required"`: left to decide, small models answer from memory (checked live
2026-11-30 with qwen3.8-flash: "Next.js 16 does not exist yet"). The older `web` plugin is
deprecated and now returns no results, so it is not used. A provider that refuses the
required choice gets one retry with the tool offered freely. Cost per search on OpenRouter:
about $0.007 (Exa) plus tokens, so it only runs when the user switches the mode on.

Needs an OpenRouter text model (CHROMASWARM_LLM_*); `CHROMASWARM_WEB_SEARCH=0` turns it off.
`uv run python -m chromaswarm.agents.web_search "câu hỏi"` checks it live.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Protocol
from urllib.parse import urlsplit

from pydantic import BaseModel

from chromaswarm.agents.llm import LLMConfig, LLMError, OpenAICompatChat, is_openrouter

log = logging.getLogger(__name__)

MAX_RESULTS = 5
MAX_SOURCES = 5
OFFERED = {"tools": [{"type": "openrouter:web_search", "parameters": {"max_results": MAX_RESULTS, "max_uses": 2}}],
           "max_tool_calls": 2}
REQUIRED = {**OFFERED, "tool_choice": "required"}

SYSTEM = """Bạn là Chroma, trợ lý thiết kế web nói tiếng Việt cho người không chuyên. Người dùng bật chế độ
“Tìm kiếm trên mạng”: hãy tìm thông tin mới trên web rồi trả lời câu hỏi của họ.

- Trả lời bằng tiếng Việt, rõ ràng, câu ngắn, tối đa 180 từ. Không dùng emoji, không dùng tiêu đề markdown.
- Tóm tắt bằng lời của bạn; không chép nguyên văn đoạn dài từ trang nguồn.
- Chỉ nêu điều có trong kết quả tìm kiếm. Không tìm thấy hoặc nguồn mâu thuẫn thì nói rõ, không bịa.
- Bạn chỉ cung cấp thông tin: không trả lời thay người dùng câu hỏi đang chờ của quy trình, không duyệt kế hoạch."""


class Source(BaseModel):
    title: str
    url: str


class WebAnswer(BaseModel):
    reply: str
    sources: list[Source] = []


def sources_from(annotations: list[dict]) -> list[Source]:
    """url_citation annotations -> unique http(s) sources, in the order the answer cites them."""
    seen: dict[str, Source] = {}
    for note in annotations:
        cite = (note.get("url_citation") if note.get("type") == "url_citation" else None) or {}
        url = str(cite.get("url") or "").strip()
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or url in seen:
            continue
        host = parts.netloc.removeprefix("www.")
        title = " ".join(str(cite.get("title") or "").split())[:120] or host
        seen[url] = Source(title=title, url=url)
    return list(seen.values())[:MAX_SOURCES]


def _refused(error: LLMError) -> bool:
    return "tool_choice" in str(error).lower()


class TextChat(Protocol):
    model: str

    def complete_text(self, system: str, user: str, *, extra_body: dict[str, Any] | None = None,
                      max_tokens: int = 900) -> tuple[str, list[dict[str, Any]]]: ...


class WebSearch:
    def __init__(self, chat: TextChat):
        self.chat = chat
        self.name = f"web:{chat.model}"
        self._mode = REQUIRED

    def answer(self, message: str, context: dict) -> WebAnswer:
        user = json.dumps({"boi_canh": context, "cau_hoi": message}, ensure_ascii=False)
        try:
            text, notes = self.chat.complete_text(SYSTEM, user, extra_body=self._mode)
        except LLMError as e:
            if self._mode is not REQUIRED or not _refused(e):
                raise
            log.warning("required web search refused, offering the tool instead: %s", e)
            self._mode = OFFERED
            text, notes = self.chat.complete_text(SYSTEM, user, extra_body=self._mode)
        return WebAnswer(reply=text[:2000], sources=sources_from(notes))


def build_web_search(env: dict[str, str] | None = None) -> WebSearch | None:
    """None when there is no OpenRouter text model (search is an OpenRouter feature) or it is switched off."""
    env = dict(os.environ if env is None else env)
    if env.get("CHROMASWARM_WEB_SEARCH", "1").strip() == "0":
        return None
    cfg = LLMConfig.from_env(env)
    if cfg is None or not is_openrouter(cfg.base_url):
        return None
    return WebSearch(OpenAICompatChat(cfg.for_role("text")))


def main() -> int:
    import sys
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    search = build_web_search()
    if search is None:
        print("Chưa bật: cần CHROMASWARM_LLM_MODEL qua OpenRouter (và CHROMASWARM_WEB_SEARCH khác 0).")
        return 1
    question = " ".join(sys.argv[1:]) or "Xu hướng thiết kế landing page năm nay là gì?"
    try:
        result = search.answer(question, {"buoc": "B1"})
    except LLMError as e:
        print(f"LỖI: {e}")
        return 1
    print(result.reply)
    for s in result.sources:
        print(f"  - {s.title}: {s.url}")
    print(f"({len(result.sources)} nguồn, tìm kiếm {'bắt buộc' if search._mode is REQUIRED else 'tùy model'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
