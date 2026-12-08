import asyncio
import os
import sys
from contextlib import AsyncExitStack

from dotenv import load_dotenv

from core.cli import CliApp
from core.cli_chat import CliChat
from core.llm.anthropic import AnthropicProvider
from core.llm.base import LLMProvider
from core.llm.gemini import GeminiProvider
from core.llm.openai_compat import OpenAICompatibleProvider
from mcp_client import MCPClient

load_dotenv()


def build_llm_provider() -> LLMProvider:
    """Instantiate the configured LLMProvider from environment variables."""
    provider_name = os.getenv("LLM_PROVIDER", "gemini").strip().lower()

    if provider_name == "gemini":
        return GeminiProvider(
            api_key=os.getenv("GEMINI_API_KEY", ""),
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        )

    if provider_name == "openai":
        return OpenAICompatibleProvider(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            base_url=os.getenv("OPENAI_BASE_URL") or None,
        )

    if provider_name == "anthropic":
        return AnthropicProvider(
            api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            model=os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514"),
        )

    raise ValueError(
        f"Unsupported LLM_PROVIDER='{provider_name}'. Expected one of: gemini, openai, anthropic."
    )


async def main() -> None:
    llm_provider = build_llm_provider()
    extra_servers = sys.argv[1:]
    clients: dict[str, MCPClient] = {}

    async with AsyncExitStack() as stack:
        doc_client = await stack.enter_async_context(
            MCPClient(command=sys.executable, args=["mcp_server.py"])
        )
        clients["doc_client"] = doc_client

        for i, server_script in enumerate(extra_servers):
            client = await stack.enter_async_context(
                MCPClient(command=sys.executable, args=[server_script])
            )
            clients[f"client_{i}_{server_script}"] = client

        chat = CliChat(
            doc_client=doc_client,
            clients=clients,
            llm_provider=llm_provider,
        )
        cli = CliApp(chat)
        await cli.initialize()
        await cli.run()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())
