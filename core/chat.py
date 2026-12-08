from core.llm.base import ChatMessage, LLMProvider
from core.tools import ToolManager
from mcp_client import MCPClient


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

    async def _process_query(self, query: str) -> None:
        self.messages.append(ChatMessage(role="user", content=query))

    async def run(self, query: str) -> str:
        await self._process_query(query)
        tools = await ToolManager.get_all_tools(self.clients)

        for _ in range(self.max_tool_rounds):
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
                return response.text

            if response.text:
                print(response.text)

            tool_results = await ToolManager.execute_tool_requests(
                self.clients, response.tool_calls
            )
            self.messages.append(
                ChatMessage(role="user", tool_results=tool_results)
            )

        raise RuntimeError(
            f"Exceeded maximum tool execution rounds ({self.max_tool_rounds})."
        )
