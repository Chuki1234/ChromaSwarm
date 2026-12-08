"""Photos searched from the chat: shown to pick, kept beside the session, used on the page."""

import asyncio
from types import SimpleNamespace

from chromaswarm.developer import photo_search
from chromaswarm.developer.content import build_copy
from chromaswarm.state_machine.pipeline_state import PipelineState


def test_only_photo_messages_go_to_the_photo_search():
    assert photo_search.wants_photos("tìm ảnh hạt cà phê rang") and photo_search.wants_photos("hình quán đẹp")
    assert not photo_search.wants_photos("Next.js 16 có gì mới?")


def _bot(keep):
    cands = [{"url": f"https://img.test/{i}.jpg", "thumb": f"https://img.test/t{i}.jpg", "creator": "Lan", "license": "CC BY", "source": "https://s.test", "needs_credit": True} for i in range(3)]
    return SimpleNamespace(text=SimpleNamespace(complete_json=lambda *a, **k: {"queries": ["roasted coffee"], "must_show": "coffee beans"}),
                           vision=SimpleNamespace(complete_json=lambda *a, **k: {"keep": keep}),
                           search=lambda q: cands, fetch=lambda c: [(x, "data:") for x in c])


def test_only_what_the_look_keeps_is_shown():
    found, why = photo_search.find(_bot([3, 1, 9]), PipelineState(session_id="s"), "ảnh hạt cà phê")
    assert [x["url"] for x in found] == ["https://img.test/2.jpg", "https://img.test/0.jpg"] and not why
    none, why = photo_search.find(_bot([]), PipelineState(session_id="s"), "ảnh hạt cà phê")
    assert none == [] and why


def test_picks_reach_the_page_first_and_are_credited(tmp_path):
    picks = photo_search.PhotoPicks(tmp_path, "s")
    rows = picks.save([{"url": "https://img.test/a.jpg", "creator": "Lan", "license": "CC BY", "needs_credit": True},
                       {"url": "http://insecure.test/b.jpg"}, "x"])
    assert [r["url"] for r in rows] == ["https://img.test/a.jpg"]
    p = PipelineState(session_id="s", raw_prompt="Tiệm bánh mì Nhà Mây bán bánh mì nướng củi")
    photo_search.apply_picks(p, tmp_path)
    copy = build_copy(p)
    assert copy.images[0] == "https://img.test/a.jpg" and "Lan" in copy.footer_line


def test_a_pick_must_be_a_photo_shown_in_this_chat(tmp_path, monkeypatch):
    from chromaswarm import main
    monkeypatch.setattr(main, "WORKSPACES", tmp_path)
    main.CHATS["pk"] = [{"role": "assistant", "text": "", "photos": [{"url": "https://img.test/a.jpg", "creator": "", "license": "CC0", "needs_credit": False}]}]
    sent = []

    async def broadcast(_sid, msg):
        sent.append(msg)

    async def snapshot(_sid):
        return {"pipeline": PipelineState(session_id="pk")}

    monkeypatch.setattr(main, "broadcast", broadcast)
    monkeypatch.setattr(main.runner, "snapshot", snapshot)
    monkeypatch.setattr(main.CHATS, "save", lambda _sid: None)
    asyncio.run(main.pick_photos("pk", ["https://img.test/a.jpg", "https://evil.test/x.jpg"]))
    assert [x["url"] for x in photo_search.PhotoPicks(tmp_path, "pk").list()] == ["https://img.test/a.jpg"]
    assert sent[-1]["picked"] == ["https://img.test/a.jpg"]
