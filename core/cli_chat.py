from typing import Optional

from mcp.types import Prompt, PromptMessage

from core.chat import Chat, EventCallback
from core.llm.base import ChatMessage, LLMProvider
from mcp_client import MCPClient


def _extract_prompt_text(prompt_message: PromptMessage) -> str:
    content = prompt_message.content
    if isinstance(content, dict):
        return content.get("text", "") if content.get("type") == "text" else ""
    if hasattr(content, "type") and getattr(content, "type") == "text":
        return getattr(content, "text", "")
    if isinstance(content, list):
        parts = []
        for item in content:
            item_type = (
                item.get("type")
                if isinstance(item, dict)
                else getattr(item, "type", None)
            )
            if item_type == "text":
                parts.append(
                    item.get("text", "")
                    if isinstance(item, dict)
                    else getattr(item, "text", "")
                )
        return "\n".join(parts)
    return ""


class CliChat(Chat):
    """Extends Chat with @resource injection and /prompt command support."""

    def __init__(
        self,
        doc_client: MCPClient,
        clients: dict[str, MCPClient],
        llm_provider: LLMProvider,
    ) -> None:
        super().__init__(llm_provider=llm_provider, clients=clients)
        self.doc_client = doc_client

    async def list_prompts(self) -> list[Prompt]:
        return await self.doc_client.list_prompts()

    async def list_docs_ids(self) -> list[str]:
        return await self.doc_client.read_resource("docs://documents")

    async def get_doc_content(self, doc_id: str) -> str:
        return await self.doc_client.read_resource(f"docs://documents/{doc_id}")

    async def get_prompt(
        self, command: str, doc_id: str
    ) -> list[PromptMessage]:
        return await self.doc_client.get_prompt(command, {"doc_id": doc_id})

    async def _extract_resources(self, query: str) -> str:
        mentions = {word[1:] for word in query.split() if word.startswith("@")}
        if not mentions:
            return ""

        doc_ids = await self.list_docs_ids()
        chunks: list[str] = []
        for doc_id in doc_ids:
            if doc_id in mentions:
                content = await self.get_doc_content(doc_id)
                chunks.append(
                    f'\n<document id="{doc_id}">\n{content}\n</document>\n'
                )
        return "".join(chunks)

    async def _process_command(self, query: str) -> bool:
        if not query.startswith("/"):
            return False

        parts = query.split()
        command = parts[0].lstrip("/")
        if len(parts) < 2:
            raise ValueError(
                f"Command '/{command}' requires a document id (e.g. '/{command} plan.md')."
            )

        prompt_messages = await self.get_prompt(command, parts[1])
        for msg in prompt_messages:
            role = "assistant" if msg.role == "assistant" else "user"
            self.messages.append(
                ChatMessage(role=role, content=_extract_prompt_text(msg))
            )
        return True

    async def _process_query(
        self, query: str, on_event: Optional[EventCallback] = None
    ) -> None:
        if query.startswith("/"):
            parts = query.split()
            cmd = parts[0].lstrip("/")
            await self._emit(
                on_event,
                {
                    "stage": "prompt",
                    "detail": f"Loading MCP prompt '/{cmd}'...",
                },
            )

        if await self._process_command(query):
            return

        added_resources = await self._extract_resources(query)
        if not added_resources:
            self.messages.append(ChatMessage(role="user", content=query))
            return

        await self._emit(
            on_event,
            {
                "stage": "resource",
                "detail": "Injected @document resource into context.",
            },
        )

        prompt = f"""The user has a question:
<query>
{query}
</query>

The following context may be useful in answering their question:
<context>
{added_resources}
</context>

Note the user's query may reference documents with "@" (e.g. "@plan.md"); the actual document id is without "@".
If the document content is already in <context>, you do not need to call a read tool for it.
Answer directly and concisely."""

        self.messages.append(ChatMessage(role="user", content=prompt))
