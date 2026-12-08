import json
from typing import Any, Optional

from core.llm.base import (
    ChatMessage,
    LLMProvider,
    LLMResponse,
    ToolCall,
    ToolDefinition,
)


class OpenAICompatibleProvider(LLMProvider):
    """LLMProvider adapter for OpenAI and compatible APIs (Groq, OpenRouter, Ollama)."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: Optional[str] = None,
    ) -> None:
        from openai import OpenAI

        if not api_key and not base_url:
            raise ValueError("OPENAI_API_KEY cannot be empty unless using a local OPENAI_BASE_URL")

        self._client = OpenAI(
            api_key=api_key or "ollama",
            base_url=base_url or None,
        )
        self._model = model

    def _to_openai_messages(
        self, messages: list[ChatMessage], system: Optional[str]
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        if system:
            result.append({"role": "system", "content": system})

        for msg in messages:
            if msg.tool_results:
                for tr in msg.tool_results:
                    result.append(
                        {
                            "role": "tool",
                            "tool_call_id": tr.tool_call_id,
                            "content": tr.content,
                        }
                    )
                continue

            if msg.role == "assistant" and msg.tool_calls:
                result.append(
                    {
                        "role": "assistant",
                        "content": msg.content or None,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in msg.tool_calls
                        ],
                    }
                )
                continue

            result.append({"role": msg.role, "content": msg.content})

        return result

    def _to_openai_tools(
        self, tools: Optional[list[ToolDefinition]]
    ) -> Optional[list[dict[str, Any]]]:
        if not tools:
            return None
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                },
            }
            for t in tools
        ]

    def chat(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[ToolDefinition]] = None,
        system: Optional[str] = None,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": self._to_openai_messages(messages, system),
        }
        openai_tools = self._to_openai_tools(tools)
        if openai_tools:
            kwargs["tools"] = openai_tools

        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0].message

        tool_calls: list[ToolCall] = []
        for tc in choice.tool_calls or []:
            args = json.loads(tc.function.arguments or "{}")
            tool_calls.append(
                ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=args,
                )
            )

        return LLMResponse(
            text=choice.content or "",
            tool_calls=tool_calls,
        )
