from typing import Optional

from google import genai
from google.genai import types

from core.llm.base import (
    ChatMessage,
    LLMProvider,
    LLMResponse,
    ToolCall,
    ToolDefinition,
)


class GeminiProvider(LLMProvider):
    """LLMProvider adapter for Google Gemini via the google-genai SDK."""

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY cannot be empty")
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def _to_gemini_contents(
        self, messages: list[ChatMessage]
    ) -> list[types.Content]:
        contents: list[types.Content] = []
        for msg in messages:
            parts: list[types.Part] = []
            if msg.content:
                parts.append(types.Part.from_text(text=msg.content))
            for tc in msg.tool_calls:
                thought_sig = tc.provider_metadata.get("thought_signature")
                parts.append(
                    types.Part(
                        function_call=types.FunctionCall(
                            name=tc.name,
                            args=tc.arguments,
                        ),
                        thought_signature=thought_sig,
                    )
                )
            for tr in msg.tool_results:
                payload = (
                    {"error": tr.content}
                    if tr.is_error
                    else {"result": tr.content}
                )
                parts.append(
                    types.Part.from_function_response(
                        name=tr.name,
                        response=payload,
                    )
                )

            gemini_role = "model" if msg.role == "assistant" else "user"
            contents.append(types.Content(role=gemini_role, parts=parts))
        return contents

    def _to_gemini_tools(
        self, tools: Optional[list[ToolDefinition]]
    ) -> Optional[list[types.Tool]]:
        if not tools:
            return None
        declarations = [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters_json_schema=t.input_schema,
            )
            for t in tools
        ]
        return [types.Tool(function_declarations=declarations)]

    def chat(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[ToolDefinition]] = None,
        system: Optional[str] = None,
    ) -> LLMResponse:
        gemini_tools = self._to_gemini_tools(tools)
        config = types.GenerateContentConfig(
            system_instruction=system or None,
            tools=gemini_tools,
        )

        response = self._client.models.generate_content(
            model=self._model,
            contents=self._to_gemini_contents(messages),
            config=config,
        )

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []

        if response.candidates and response.candidates[0].content:
            parts = response.candidates[0].content.parts or []
            for idx, part in enumerate(parts):
                if part.text:
                    text_parts.append(part.text)
                elif part.function_call:
                    fc = part.function_call
                    call_id = getattr(fc, "id", None) or f"gemini_{idx}_{fc.name}"
                    metadata = {}
                    if getattr(part, "thought_signature", None) is not None:
                        metadata["thought_signature"] = part.thought_signature
                    tool_calls.append(
                        ToolCall(
                            id=call_id,
                            name=fc.name,
                            arguments=dict(fc.args or {}),
                            provider_metadata=metadata,
                        )
                    )

        return LLMResponse(
            text="\n".join(text_parts),
            tool_calls=tool_calls,
        )
