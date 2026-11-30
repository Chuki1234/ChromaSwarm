"""Composer web search mode: request shape, sources, fallback, and that it never moves the pipeline."""

from fastapi.testclient import TestClient

from chromaswarm.agents.llm import LLMError
from chromaswarm.agents.web_search import OFFERED, REQUIRED, WebAnswer, WebSearch, build_web_search, sources_from

OPENROUTER = {"CHROMASWARM_LLM_MODEL": "qwen/qwen3.8-flash", "CHROMASWARM_LLM_API_KEY": "k",
              "CHROMASWARM_LLM_BASE_URL": "https://openrouter.ai/api/v1"}


def cite(url, title="Trang"):
    return {"type": "url_citation", "url_citation": {"url": url, "title": title, "start_index": 0, "end_index": 0}}


class FakeText:
    model = "fake"

    def __init__(self, replies):
        self.replies = list(replies)
        self.bodies = []

    def complete_text(self, system, user, *, extra_body=None, max_tokens=900):
        self.bodies.append(extra_body)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_sources_are_unique_http_links_in_citation_order():
    notes = [cite("https://www.nextjs.org/blog/next-16", "Next.js 16"), cite("https://www.nextjs.org/blog/next-16"),
             cite("javascript:alert(1)"), {"type": "file_citation"}, cite("https://a.dev/x", "")]
    assert [(s.title, s.url) for s in sources_from(notes)] == [
        ("Next.js 16", "https://www.nextjs.org/blog/next-16"), ("a.dev", "https://a.dev/x")]
    assert len(sources_from([cite(f"https://s{i}.dev") for i in range(9)])) == 5


def test_search_is_required_and_falls_back_once_when_refused():
    chat = FakeText([("Có Turbopack ổn định.", [cite("https://nextjs.org/blog/next-16")])])
    answer = WebSearch(chat).answer("Next.js 16 có gì mới?", {"buoc": "B3"})
    assert answer.reply == "Có Turbopack ổn định." and answer.sources[0].url == "https://nextjs.org/blog/next-16"
    assert chat.bodies == [REQUIRED] and chat.bodies[0]["tool_choice"] == "required"
    assert chat.bodies[0]["tools"][0]["type"] == "openrouter:web_search"

    chat = FakeText([LLMError("BadRequestError: tool_choice required is not supported"), ("Trả lời.", [])])
    search = WebSearch(chat)
    assert search.answer("?", {}).reply == "Trả lời."
    assert chat.bodies == [REQUIRED, OFFERED]

    chat = FakeText([LLMError("APITimeoutError: timed out")])
    try:
        WebSearch(chat).answer("?", {})
        raise AssertionError("other provider errors must surface")
    except LLMError:
        assert chat.bodies == [REQUIRED]


def test_only_built_for_an_openrouter_model_and_can_be_switched_off():
    assert build_web_search({}) is None
    assert build_web_search({**OPENROUTER, "CHROMASWARM_LLM_BASE_URL": "http://localhost:11434/v1"}) is None
    assert build_web_search({**OPENROUTER, "CHROMASWARM_WEB_SEARCH": "0"}) is None
    assert isinstance(build_web_search(OPENROUTER), WebSearch)


def test_web_message_answers_with_sources_and_keeps_the_pending_question(monkeypatch):
    from chromaswarm import main

    class Fake:
        def __init__(self):
            self.asked = []

        def answer(self, message, context):
            self.asked.append((message, context))
            return WebAnswer(reply="Xu hướng: chữ lớn, nhiều khoảng trắng.",
                             sources=sources_from([cite("https://example.com/trend", "Xu hướng")]))

    fake = Fake()
    monkeypatch.setattr(main, "web_search", fake)
    with TestClient(main.app).websocket_connect("/ws/session/web-ws") as ws:
        first = ws.receive_json()
        assert first["question"]["key"] == "mode" and first["web_search"] is True
        ws.send_json({"type": "chat", "text": "creative"})
        ws.receive_json()
        assert ws.receive_json()["question"]["key"] == "raw_prompt"
        ws.send_json({"type": "chat", "text": "Xu hướng landing page năm nay?", "web": True})
        assert ws.receive_json() == {"type": "chat", "role": "user", "text": "Xu hướng landing page năm nay?", "web": True}
        reply = ws.receive_json()
        assert reply["role"] == "assistant" and reply["intent"] == "ask" and reply["web"] is True
        assert reply["sources"] == [{"title": "Xu hướng", "url": "https://example.com/trend"}]
        assert fake.asked[0][1]["buoc"] == "B1" and fake.asked[0][1]["cau_hoi_dang_cho"]
        # The graph never moved: the next plain message still answers the B1 question.
        ws.send_json({"type": "chat", "text": "Mình muốn làm web bán giày thể thao"})
        assert ws.receive_json()["role"] == "user"
        assert ws.receive_json()["question"]["key"] == "selected_page"


def test_web_message_without_search_configured_is_an_error_not_an_answer(monkeypatch):
    from chromaswarm import main

    monkeypatch.setattr(main, "web_search", None)
    with TestClient(main.app).websocket_connect("/ws/session/web-off") as ws:
        assert ws.receive_json()["web_search"] is False
        ws.send_json({"type": "chat", "text": "creative"})
        ws.receive_json()
        ws.receive_json()
        ws.send_json({"type": "chat", "text": "tìm giúp mình", "web": True})
        msg = ws.receive_json()
        assert msg["type"] == "error" and "OpenRouter" in msg["message"]


def test_failed_search_reports_an_error(monkeypatch):
    from chromaswarm import main

    class Down:
        def answer(self, message, context):
            raise LLMError("down")

    monkeypatch.setattr(main, "web_search", Down())
    with TestClient(main.app).websocket_connect("/ws/session/web-down") as ws:
        ws.receive_json()
        ws.send_json({"type": "chat", "text": "creative"})
        ws.receive_json()
        ws.receive_json()
        ws.send_json({"type": "chat", "text": "tìm giúp mình", "web": True})
        assert ws.receive_json()["web"] is True
        assert ws.receive_json() == {"type": "error", "message": "Chưa tìm kiếm trên mạng được lúc này."}
