import json
from typing import Optional

from mcp.types import TextContent

from core.llm.base import ToolCall, ToolDefinition, ToolResult
from mcp_client import MCPClient


class ToolManager:
    """Bridges MCPClient tools with provider-agnostic LLM ToolDefinition/ToolResult."""

    @classmethod
    async def get_all_tools(
        cls, clients: dict[str, MCPClient]
    ) -> list[ToolDefinition]:
        tools: list[ToolDefinition] = []
        for client in clients.values():
            for t in await client.list_tools():
                tools.append(
                    ToolDefinition(
                        name=t.name,
                        description=t.description or "",
                        input_schema=t.inputSchema,
                    )
                )
        return tools

    @classmethod
    async def _find_client_with_tool(
        cls, clients: list[MCPClient], tool_name: str
    ) -> Optional[MCPClient]:
        for client in clients:
            tools = await client.list_tools()
            if any(t.name == tool_name for t in tools):
                return client
        return None

    @classmethod
    async def execute_tool_requests(
        cls,
        clients: dict[str, MCPClient],
        tool_calls: list[ToolCall],
    ) -> list[ToolResult]:
        results: list[ToolResult] = []
        client_list = list(clients.values())

        for tc in tool_calls:
            client = await cls._find_client_with_tool(client_list, tc.name)
            if not client:
                results.append(
                    ToolResult(
                        tool_call_id=tc.id,
                        name=tc.name,
                        content=f"Could not find tool '{tc.name}'",
                        is_error=True,
                    )
                )
                continue

            try:
                tool_output = await client.call_tool(tc.name, tc.arguments)
                items = tool_output.content if tool_output else []
                text_items = [
                    item.text for item in items if isinstance(item, TextContent)
                ]
                results.append(
                    ToolResult(
                        tool_call_id=tc.id,
                        name=tc.name,
                        content=json.dumps(text_items),
                        is_error=bool(tool_output and tool_output.isError),
                    )
                )
            except Exception as exc:
                results.append(
                    ToolResult(
                        tool_call_id=tc.id,
                        name=tc.name,
                        content=json.dumps(
                            {"error": f"Error executing tool '{tc.name}': {exc}"}
                        ),
                        is_error=True,
                    )
                )

        return results
