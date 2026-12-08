# Architecture Overview

The application is divided into three layers:
1. MCP Server (`mcp_server.py`): exposes local files safely.
2. MCP Client (`mcp_client.py`): manages the stdio transport and ClientSession.
3. LLM Core (`core/`): orchestrates chat turns and tool calling through `LLMProvider`.
4. Ejemplo
