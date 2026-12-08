from types import SimpleNamespace

import pytest
from mcp.types import TextContent

from core.chat import Chat
from core.llm.anthropic import AnthropicProvider
from core.llm.base import (
    ChatMessage,
    LLMProvider,
    LLMResponse,
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from core.llm.gemini import GeminiProvider
from core.llm.openai_compat import OpenAICompatibleProvider


class FakeLLMProvider(LLMProvider):
    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = iter(responses)
        self.calls: list[list[ChatMessage]] = []

    def chat(self, messages, tools=None, system=None) -> LLMResponse:
        self.calls.append(list(messages))
        return next(self._responses)


class FakeMCPClient:
    async def list_tools(self):
        return [
            SimpleNamespace(
                name="read_doc_contents",
                description="Read a doc",
                inputSchema={
                    "type": "object",
                    "properties": {"doc_id": {"type": "string"}},
                    "required": ["doc_id"],
                },
            )
        ]

    async def call_tool(self, tool_name: str, tool_input: dict):
        return SimpleNamespace(
            content=[TextContent(type="text", text=f"content of {tool_input['doc_id']}")],
            isError=False,
        )


@pytest.mark.asyncio
async def test_chat_tool_loop_with_fake_provider():
    provider = FakeLLMProvider(
        [
            LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="tc_1",
                        name="read_doc_contents",
                        arguments={"doc_id": "plan.md"},
                    )
                ],
            ),
            LLMResponse(text="Here is the summary."),
        ]
    )
    chat = Chat(llm_provider=provider, clients={"doc_client": FakeMCPClient()})
    answer = await chat.run("Summarize plan.md")

    assert answer == "Here is the summary."
    assert len(provider.calls) == 2
    assert chat.messages[2].tool_results[0].name == "read_doc_contents"
    assert "content of plan.md" in chat.messages[2].tool_results[0].content


def test_openai_provider_message_translation():
    provider = OpenAICompatibleProvider(api_key="test-key", model="gpt-4o-mini")
    msgs = [
        ChatMessage(role="user", content="Hi"),
        ChatMessage(
            role="assistant",
            tool_calls=[ToolCall(id="c1", name="read_doc", arguments={"id": "a.md"})],
        ),
        ChatMessage(
            role="user",
            tool_results=[ToolResult(tool_call_id="c1", name="read_doc", content="ok")],
        ),
    ]
    translated = provider._to_openai_messages(msgs, system="Be concise.")
    assert translated[0] == {"role": "system", "content": "Be concise."}
    assert translated[2]["tool_calls"][0]["function"]["name"] == "read_doc"
    assert translated[3] == {"role": "tool", "tool_call_id": "c1", "content": "ok"}


def test_anthropic_provider_message_translation():
    provider = AnthropicProvider(api_key="test-key", model="claude-sonnet-4-20250514")
    msgs = [
        ChatMessage(role="user", content="Hi"),
        ChatMessage(
            role="assistant",
            tool_calls=[ToolCall(id="c1", name="read_doc", arguments={"id": "a.md"})],
        ),
        ChatMessage(
            role="user",
            tool_results=[
                ToolResult(tool_call_id="c1", name="read_doc", content="ok", is_error=False)
            ],
        ),
    ]
    translated = provider._to_anthropic_messages(msgs)
    assert translated[1]["content"][0]["type"] == "tool_use"
    assert translated[2]["content"][0]["type"] == "tool_result"


def test_gemini_provider_preserves_thought_signature():
    provider = GeminiProvider(api_key="test-key")
    msgs = [
        ChatMessage(
            role="assistant",
            tool_calls=[
                ToolCall(
                    id="g1",
                    name="read_doc",
                    arguments={"id": "a.md"},
                    provider_metadata={"thought_signature": b"sig123"},
                )
            ],
        )
    ]
    contents = provider._to_gemini_contents(msgs)
    assert contents[0].role == "model"
    assert contents[0].parts[0].thought_signature == b"sig123"
    assert provider._to_gemini_tools(
        [ToolDefinition(name="t", description="d", input_schema={"type": "object"})]
    )
