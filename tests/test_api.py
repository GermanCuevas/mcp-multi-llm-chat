import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api


class FakeDocClient:
    async def list_tools(self):
        return [
            SimpleNamespace(
                name="read_doc_contents",
                description="Read a document",
                inputSchema={
                    "type": "object",
                    "properties": {"doc_id": {"type": "string"}},
                },
            )
        ]


class FakeChat:
    def __init__(self) -> None:
        self.messages = []
        self._docs = {"plan.md": "# Plan\nPhase 1"}
        self.clients = {"doc_client": FakeDocClient()}
        self.llm_provider = SimpleNamespace(
            chat=lambda messages: SimpleNamespace(text="OK")
        )

    async def list_docs_ids(self) -> list[str]:
        return sorted(self._docs.keys())

    async def get_doc_content(self, doc_id: str) -> str:
        if doc_id not in self._docs:
            raise ValueError(f"Document '{doc_id}' not found")
        return self._docs[doc_id]

    async def list_prompts(self):
        return [
            SimpleNamespace(
                name="summarize",
                description="Summarize a document",
                arguments=[SimpleNamespace(name="doc_id")],
            )
        ]

    async def run(self, query: str, on_event=None) -> str:
        if on_event:
            await on_event({"stage": "llm_thinking", "detail": "Thinking..."})
            await on_event({"stage": "done", "detail": "Response ready."})
        self.messages.append(query)
        return f"Echo: {query}"


@pytest.fixture
def client():
    api.app.state.chat = FakeChat()
    api.app.state.chat_lock = asyncio.Lock()
    api.app.state.provider_name = "gemini"
    api.app.state.model_name = "gemini-3.5-flash-lite"
    api.app.state.llm_status = {"code": 200, "ok": True, "message": "Ready"}
    @asynccontextmanager
    async def noop_lifespan(_app):
        yield

    # Bypass real MCP subprocess/LLM startup in unit tests
    original_lifespan = api.app.router.lifespan_context
    api.app.router.lifespan_context = noop_lifespan
    try:
        with TestClient(api.app) as test_client:
            yield test_client
    finally:
        api.app.router.lifespan_context = original_lifespan


def test_health_endpoint(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {
        "status": "ok",
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
        "llm_status": {"code": 200, "ok": True, "message": "Ready"},
    }

    ping = client.post("/api/health/ping")
    assert ping.status_code == 200
    assert ping.json() == {"code": 200, "ok": True, "message": "OK"}


def test_resources_and_prompts_endpoints(client: TestClient):
    res_list = client.get("/api/resources")
    assert res_list.status_code == 200
    assert res_list.json() == {"resources": ["plan.md"]}

    res_doc = client.get("/api/resources/plan.md")
    assert res_doc.status_code == 200
    assert res_doc.json()["content"] == "# Plan\nPhase 1"

    res_missing = client.get("/api/resources/missing.md")
    assert res_missing.status_code == 404

    res_prompts = client.get("/api/prompts")
    assert res_prompts.status_code == 200
    assert res_prompts.json()["prompts"][0]["name"] == "summarize"

    res_tools = client.get("/api/tools")
    assert res_tools.status_code == 200
    assert res_tools.json()["tools"][0] == {
        "name": "read_doc_contents",
        "description": "Read a document",
        "parameters": ["doc_id"],
    }


def test_chat_and_reset_endpoints(client: TestClient):
    res = client.post("/api/chat", json={"message": "Hola @plan.md"})
    assert res.status_code == 200
    assert res.json() == {
        "response": "Echo: Hola @plan.md",
        "resources": ["plan.md"],
    }

    bad = client.post("/api/chat", json={"message": "   "})
    assert bad.status_code == 400

    reset = client.post("/api/reset")
    assert reset.status_code == 200
    assert len(api.app.state.chat.messages) == 0


def test_chat_stream_endpoint(client: TestClient):
    res = client.post("/api/chat/stream", json={"message": "Hola"})
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    assert '"stage": "llm_thinking"' in res.text
    assert '"stage": "final"' in res.text
    assert '"response": "Echo: Hola"' in res.text
