import inspect
from typing import Any, Awaitable, Callable, Optional

from core.llm.base import ChatMessage, LLMProvider
from core.tools import ToolManager
from mcp_client import MCPClient

EventCallback = Callable[[dict[str, Any]], Awaitable[None] | None]


class Chat:
    """Provider-agnostic conversation loop with MCP tool execution."""

    def __init__(
        self,
        llm_provider: LLMProvider,
        clients: dict[str, MCPClient],
        max_tool_rounds: int = 10,
    ) -> None:
        self.llm_provider = llm_provider
        self.clients = clients
        self.max_tool_rounds = max_tool_rounds
        self.messages: list[ChatMessage] = []

    async def _emit(
        self, on_event: Optional[EventCallback], event: dict[str, Any]
    ) -> None:
        if not on_event:
            return
        result = on_event(event)
        if inspect.isawaitable(result):
            await result

    async def _process_query(
        self, query: str, on_event: Optional[EventCallback] = None
    ) -> None:
        self.messages.append(ChatMessage(role="user", content=query))

    async def run(
        self, query: str, on_event: Optional[EventCallback] = None
    ) -> str:
        await self._process_query(query, on_event=on_event)
        tools = await ToolManager.get_all_tools(self.clients)

        for round_idx in range(1, self.max_tool_rounds + 1):
            await self._emit(
                on_event,
                {
                    "stage": "llm_thinking",
                    "round": round_idx,
                    "detail": f"Analyzing request with LLM (round {round_idx})...",
                },
            )
            response = self.llm_provider.chat(
                messages=self.messages,
                tools=tools,
            )

            self.messages.append(
                ChatMessage(
                    role="assistant",
                    content=response.text,
                    tool_calls=response.tool_calls,
                )
            )

            if not response.wants_tool_use:
                await self._emit(
                    on_event,
                    {
                        "stage": "done",
                        "detail": "Response ready.",
                    },
                )
                return response.text

            if response.text:
                print(response.text)

            for tc in response.tool_calls:
                await self._emit(
                    on_event,
                    {
                        "stage": "tool_call",
                        "tool": tc.name,
                        "arguments": tc.arguments,
                        "detail": f"Calling MCP tool '{tc.name}'",
                    },
                )

            tool_results = await ToolManager.execute_tool_requests(
                self.clients, response.tool_calls
            )

            for tr in tool_results:
                await self._emit(
                    on_event,
                    {
                        "stage": "tool_result",
                        "tool": tr.name,
                        "is_error": tr.is_error,
                        "detail": f"Received result from '{tr.name}'",
                    },
                )

            self.messages.append(
                ChatMessage(role="user", tool_results=tool_results)
            )

        raise RuntimeError(
            f"Exceeded maximum tool execution rounds ({self.max_tool_rounds})."
        )
