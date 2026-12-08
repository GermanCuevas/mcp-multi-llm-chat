# MCP Multi-LLM Document Chat

**Language:** English | [Español](README.es.md)  
**Live Demo:** [https://mcp-multi-llm-chat.onrender.com](https://mcp-multi-llm-chat.onrender.com) *(Note: hosted on Render Free tier; first visit after 15 min of inactivity may take ~40s to wake up)*

A provider-agnostic **Web App (FastAPI + React)** and **Interactive CLI** built around the **Model Context Protocol (MCP)** in Python.  
It exposes local `.md` and `.txt` documents via all three MCP primitives (**Tools**, **Resources**, and **Prompts**) and decouples chat orchestration from any specific AI SDK using the **Provider / Adapter pattern**.

---

## Key Features

- **All 3 MCP Primitives in Action:**
  - **Resources (`@mcp.resource`):** App-controlled read-only context injection via `@filename`.
  - **Prompts (`@mcp.prompt`):** User-controlled slash commands (`/summarize`, `/format`).
  - **Tools (`@mcp.tool`):** LLM-controlled functions (`read_doc_contents`, `edit_document`, `create_document`).
- **Provider / Adapter Architecture (`core/llm/`):** Switch seamlessly between **Google Gemini**, **OpenAI-compatible APIs** (OpenAI, Groq, OpenRouter, Ollama), and **Anthropic (Claude)** via `.env` without changing application code.
- **Interactive Web UI (React + FastAPI SSE):**
  - Live **MCP Primitives Explorer** sidebar showing who activates each primitive (`App`, `User`, or `LLM`).
  - Real-time **Robot Pipeline Visualizer** powered by Server-Sent Events (`/api/chat/stream`) and per-message **MCP Trace**.
  - Live LLM HTTP status indicator (`200 OK` / `429 ERR`) + on-demand `Ping` check.
- **Dual Interface:** Same core powers both the terminal CLI (`main.py`) and the Web API (`api.py`).
- **Security & Testing:** Path traversal protection, extension allowlisting, per-IP rate limiting, and an 18-test `pytest` suite.

---

## Architecture

```text
+-------------------------------+   +-------------------------------+
|    React Web UI (web/src/)    |   |      CliApp (core/cli.py)     |
|  SSE Pipeline + Primitives UI |   |   Terminal @ / autocomplete   |
+---------------+---------------+   +---------------+---------------+
                | HTTP / SSE                        |
                v                                   |
+-------------------------------+                   |
|     FastAPI (api.py)          |                   |
+---------------+---------------+                   |
                |                                   |
                +-----------------+-----------------+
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

### MCP Primitives Summary
| Primitive | Who triggers it | Implemented in `mcp_server.py` |
|---|---|---|
| **Resources** (`@mcp.resource`) | The client app (`@filename`) | `docs://documents`, `docs://documents/{doc_id}` |
| **Prompts** (`@mcp.prompt`) | The user (`/command`) | `format`, `summarize` |
| **Tools** (`@mcp.tool`) | The LLM autonomously | `read_doc_contents`, `edit_document`, `create_document` |

---

## Quickstart

### 1. Create a virtual environment and install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate

# Default (Gemini + FastAPI + CLI)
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

To switch providers, update `LLM_PROVIDER`:
- **OpenAI / Groq / Ollama:** `LLM_PROVIDER=openai`, `OPENAI_API_KEY=...`, `OPENAI_MODEL=...`, and optional `OPENAI_BASE_URL=...`
- **Anthropic (Claude):** `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=...`, `CLAUDE_MODEL=...`

### 3. Option A — Run the Web UI (FastAPI + React)
Terminal 1 (Backend):
```bash
source .venv/bin/activate
uvicorn api:app --reload
```
Terminal 2 (Frontend):
```bash
cd web
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Option B — Run the Interactive CLI
```bash
source .venv/bin/activate
python main.py
```

---

## Inspecting the MCP Server Standalone
Test `mcp_server.py` directly using the official **MCP Inspector** (requires Node.js >= 22):
```bash
npx @modelcontextprotocol/inspector .venv/bin/python mcp_server.py
```

---

## Running Tests
```bash
pytest -v
```
Covers MCP server CRUD operations, path traversal blocking, prompt interpolation, provider-agnostic tool loop, adapter translations, and FastAPI endpoints (including SSE streaming).
