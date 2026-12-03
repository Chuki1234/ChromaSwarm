import os

# Keep the suite offline and deterministic even when backend/.env configures a
# real model: load_dotenv never overrides a variable that is already set.
os.environ["CHROMASWARM_LLM_MODEL"] = ""
# The WebSocket tests drive the real app module: no Next.js builds or browser windows there.
os.environ["CHROMASWARM_BUILD"] = "0"
# Never attach to the developer's own browser from a test (test_user_browser.py brings its own).
os.environ["CHROMASWARM_BROWSER"] = "window"
# Sessions in memory: the suite never writes workspaces/.state/sessions.sqlite.
os.environ["CHROMASWARM_STATE_DB"] = ""
# Fail on any checkpoint type missing from graph.SERDE's allowlist (it would be dropped on resume).
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

# Attachment tests must never write into a developer's configured Supabase project.
import pytest
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""

@pytest.fixture(autouse=True)
def isolated_attachment_repository(monkeypatch):
    from chromaswarm import attachment_repository as module
    repo = module.MemoryAttachments()
    monkeypatch.setattr(module, "_repository", repo)
    return repo
