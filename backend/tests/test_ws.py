from fastapi.testclient import TestClient

from chromaswarm.main import app


def test_ws_drives_pipeline():
    client = TestClient(app)
    with client.websocket_connect("/ws/session/ws-demo") as ws:
        first = ws.receive_json()
        assert first["state"]["step"] == "B1"
        assert first["question"]["key"] == "mode"
        ws.send_json({"type": "answer", "value": "creative"})
        assert ws.receive_json()["question"]["key"] == "raw_prompt"
        assert "write_workspace_file" not in first["tools"]

        ws.send_json({"type": "answer", "value": "Làm web bán giày thể thao"})
        msg = ws.receive_json()
        assert msg["state"]["step"] == "B2"
        assert msg["question"]["recommended"] == "landing"

        ws.send_json({"type": "approve_plan"})
        assert ws.receive_json()["type"] == "error"


def test_without_supabase_the_first_message_goes_straight_over_the_socket():
    """Storing messages needs Supabase; talking to Chroma does not."""
    client = TestClient(app)
    with client.websocket_connect("/ws/session/ws-no-store") as ws:
        first = ws.receive_json()
        assert first["cloud_files"] in (True, False)
        ws.send_json({"type": "creative_prompt", "text": "Làm web bán giày thể thao"})
        seen = []
        while not seen or (seen[-1].get("question") or {}).get("step") != "B2":
            seen.append(ws.receive_json())
            assert seen[-1].get("type") != "error", seen[-1]
            assert len(seen) < 12
        assert any(m.get("type") == "chat" and m["text"] == "Làm web bán giày thể thao" for m in seen)


def test_two_connections_opening_a_new_session_both_get_its_question(monkeypatch):
    """The Studio opens two sockets almost at once (React dev double mount, a quick reload). The second one
    must not be told the half-started session is "running": nothing would ever update it again."""
    import asyncio

    from fastapi import WebSocketDisconnect

    from chromaswarm import main

    class Socket:
        def __init__(self):
            self.sent = []

        async def accept(self):
            pass

        async def send_json(self, message):
            self.sent.append(message)

        async def receive_json(self):
            raise WebSocketDisconnect()

    async def run():
        saver = (await main.runner.graph()).checkpointer
        put = saver.aput

        async def slow_put(*args, **kwargs):  # a checkpoint takes a moment to be written
            saved = await put(*args, **kwargs)
            await asyncio.sleep(0.05)
            return saved

        monkeypatch.setattr(saver, "aput", slow_put)
        first, second = Socket(), Socket()

        async def late():
            await asyncio.sleep(0.02)
            await main.session_ws(second, "ws-two-tabs")

        await asyncio.gather(main.session_ws(first, "ws-two-tabs"), late())
        return first, second

    for socket in asyncio.run(run()):
        state = next(m for m in socket.sent if m["type"] == "state")
        assert state["running"] is False
        assert state["question"]["key"] == "mode"
