# MCP Multi-LLM Document Chat

A provider-agnostic interactive CLI and **Model Context Protocol (MCP)** server/client built in Python.  
It exposes local `.md` and `.txt` documents via all three MCP primitives (**Tools**, **Resources**, and **Prompts**) and decouples the chat orchestration from any specific AI SDK using the **Provider / Adapter pattern**.

---

## Architecture

```text
+-------------------------------------------------------------------+
|                         CliApp (core/cli.py)                      |
|               Interactive terminal UI (@ and / autocomplete)      |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                      CliChat / Chat (core/)                       |
|      Provider-agnostic conversation loop & MCP resource/prompt    |
+----------------+---------------------------------+----------------+
                 |                                 |
                 v                                 v
+---------------------------------+   +-----------------------------+
|     LLMProvider (core/llm/)     |   |   ToolManager + MCPClient   |
|  - GeminiProvider               |   |     (stdio JSON-RPC)        |
|  - OpenAICompatibleProvider     |   +--------------+--------------+
|    (OpenAI, Groq, Ollama, etc.) |                  |
|  - AnthropicProvider (Claude)   |                  v
+---------------------------------+   +-----------------------------+
                                      |   MCP Server (mcp_server.py)|
                                      |   Safe local docs/ I/O      |
                                      +-----------------------------+
```

### MCP Primitives Implemented
| Primitive | Who triggers it | Implemented in `mcp_server.py` |
|---|---|---|
| **Tools** (`@mcp.tool`) | The LLM autonomously | `read_doc_contents`, `edit_document`, `create_document` |
| **Resources** (`@mcp.resource`) | The client app (`@filename`) | `docs://documents`, `docs://documents/{doc_id}` |
| **Prompts** (`@mcp.prompt`) | The user (`/command`) | `format`, `summarize` |

### Security Highlights
- Path traversal protection (`_resolve_doc_path`) confines all file operations to `docs/`.
- Extension allowlist restricts operations to `.md` and `.txt` files.
- `.env` is excluded via `.gitignore`; `.env.example` provides a safe template.

---

## Quickstart

### 1. Create a virtual environment and install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate

# Default (Gemini)
pip install -e .

# Or install all optional LLM providers + test tools
pip install -e ".[all,dev]"
```

### 2. Configure environment variables
```bash
cp .env.example .env
```
Edit `.env` and set your provider and API key:
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

To switch providers without changing any application code, update `LLM_PROVIDER`:
- **OpenAI / Groq / Ollama:** `LLM_PROVIDER=openai`, `OPENAI_API_KEY=...`, `OPENAI_MODEL=...`, and optional `OPENAI_BASE_URL=...`
- **Anthropic (Claude):** `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=...`, `CLAUDE_MODEL=...`

### 3. Run the CLI
```bash
python main.py
```
Inside the prompt:
- Type `@` to autocomplete and attach a document as an MCP Resource.
- Type `/` (then `Space`) to run a parameterized MCP Prompt (e.g. `/summarize plan.md` or `/format notes.txt`).
- Ask natural language questions or instruct the assistant to read, edit, or create documents in `docs/`.

### 4. Or Run the Web UI (FastAPI + React)
Start the FastAPI backend (Terminal 1):
```bash
source .venv/bin/activate
uvicorn api:app --reload
```
Start the React frontend (Terminal 2):
```bash
cd web
npm install
npm run dev
```
Then open `http://localhost:5173`.

---

## Inspecting the MCP Server Standalone
You can inspect and test `mcp_server.py` without connecting an LLM using the **MCP Inspector** (requires Node.js >= 22):
```bash
npx @modelcontextprotocol/inspector .venv/bin/python mcp_server.py
```

---

## Running Tests
```bash
pytest -v
```
Covers:
- MCP server CRUD operations, path traversal blocking, and prompt interpolation (`tests/test_mcp_server.py`).
- Provider-agnostic tool loop and message translation for Gemini, OpenAI-compatible, and Anthropic adapters (`tests/test_llm_adapters.py`).
