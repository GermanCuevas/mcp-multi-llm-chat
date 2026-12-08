from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal, Optional


@dataclass(frozen=True)
class ToolDefinition:
    """Provider-agnostic description of a tool exposed to an LLM."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """A tool invocation requested by the LLM."""

    id: str
    name: str
    arguments: dict[str, Any]
    provider_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolResult:
    """Output returned from executing a tool."""

    tool_call_id: str
    name: str
    content: str
    is_error: bool = False


@dataclass
class ChatMessage:
    """Provider-agnostic conversation message."""

    role: Literal["user", "assistant"]
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response returned by any LLMProvider."""

    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)

    @property
    def wants_tool_use(self) -> bool:
        return len(self.tool_calls) > 0


class LLMProvider(ABC):
    """Abstract adapter interface for LLM backends (Gemini, OpenAI, Anthropic, etc.)."""

    @abstractmethod
    def chat(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[ToolDefinition]] = None,
        system: Optional[str] = None,
    ) -> LLMResponse:
        """Send conversation history and optional tools, returning a normalized response."""
        raise NotImplementedError
