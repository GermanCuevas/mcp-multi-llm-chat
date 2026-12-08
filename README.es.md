# MCP Multi-LLM Document Chat

**Idioma:** [English](README.md) | Español  
**Demo en Vivo:** [https://mcp-multi-llm-chat.onrender.com](https://mcp-multi-llm-chat.onrender.com) *(Nota: alojado en el plan gratuito de Render; la primera visita tras 15 min de inactividad puede demorar ~40s en despertar el contenedor)*

Aplicación **Web (FastAPI + React)** y **CLI interactiva** construida en Python sobre **Model Context Protocol (MCP)** y desacoplada del proveedor de IA mediante el patrón **Provider / Adapter**.  
Expone documentos locales (`.md` y `.txt`) implementando las tres primitivas de MCP (**Resources**, **Prompts** y **Tools**).

---

## Características Principales

- **Las 3 Primitivas de MCP en acción:**
  - **Resources (`@mcp.resource`):** controlados por la aplicación; inyectan datos de solo lectura al escribir `@archivo` sin gastar una ronda extra de *tool calling*.
  - **Prompts (`@mcp.prompt`):** controlados por el usuario mediante comandos `/` (`/summarize`, `/format`).
  - **Tools (`@mcp.tool`):** controladas autónomamente por el LLM (`read_doc_contents`, `edit_document`, `create_document`).
- **Arquitectura Multi-Proveedor (`core/llm/`):** permite alternar entre **Google Gemini**, **APIs compatibles con OpenAI** (OpenAI, Groq, OpenRouter, Ollama) y **Anthropic (Claude)** cambiando únicamente variables en `.env`.
- **Web UI Interactiva (React + FastAPI SSE):**
  - Sidebar **MCP Primitives Explorer** que muestra en vivo las 3 primitivas y quién activa cada una (`App`, `User` o `LLM`).
  - **Visualizador del Pipeline en tiempo real** vía Server-Sent Events (`/api/chat/stream`) y detalle desplegable **MCP Trace** en cada respuesta.
  - Indicador de estado HTTP del LLM (`200 OK` / `429 ERR`) y botón `Ping` bajo demanda.
- **Doble interfaz sobre el mismo Core:** la misma lógica en `core/` impulsa tanto la CLI en terminal (`main.py`) como la API Web (`api.py`).
- **Seguridad y Testing:** protección contra *path traversal*, lista blanca de extensiones (`.md`, `.txt`), *rate limiting* por IP y suite de 18 tests con `pytest`.

---

## Arquitectura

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
|      Loop de conversación agnóstico + recursos y prompts MCP      |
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
                                      |   Lectura/escritura segura  |
                                      +-----------------------------+
```

### Resumen de Primitivas MCP
| Primitiva | ¿Quién la activa? | Implementada en `mcp_server.py` |
|---|---|---|
| **Resources** (`@mcp.resource`) | La app cliente (`@archivo`) | `docs://documents`, `docs://documents/{doc_id}` |
| **Prompts** (`@mcp.prompt`) | El usuario (`/comando`) | `format`, `summarize` |
| **Tools** (`@mcp.tool`) | El LLM de forma autónoma | `read_doc_contents`, `edit_document`, `create_document` |

---

## Inicio Rápido

### 1. Crear entorno virtual e instalar dependencias
```bash
python3 -m venv .venv
source .venv/bin/activate

# Instalación base (Gemini + FastAPI + CLI)
pip install -e .

# O instalar todos los proveedores opcionales + herramientas de test
pip install -e ".[all,dev]"
```

### 2. Configurar variables de entorno
```bash
cp .env.example .env
```
Editá `.env` con tu proveedor y API key:
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=tu_clave_aqui
GEMINI_MODEL=gemini-3.5-flash-lite
```

Para cambiar de proveedor sin tocar el código, actualizá `LLM_PROVIDER`:
- **OpenAI / Groq / Ollama:** `LLM_PROVIDER=openai`, `OPENAI_API_KEY=...`, `OPENAI_MODEL=...` y opcionalmente `OPENAI_BASE_URL=...`
- **Anthropic (Claude):** `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=...`, `CLAUDE_MODEL=...`

### 3. Opción A — Ejecutar la Web UI (FastAPI + React)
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
Abrí `http://localhost:5173`.

### 4. Opción B — Ejecutar la CLI en terminal
```bash
source .venv/bin/activate
python main.py
```

---

## Probar el Servidor MCP de forma aislada
Podés inspeccionar `mcp_server.py` sin conectar ningún LLM usando **MCP Inspector** (requiere Node.js >= 22):
```bash
npx @modelcontextprotocol/inspector .venv/bin/python mcp_server.py
```

---

## Ejecutar Tests
```bash
pytest -v
```
Cubre operaciones CRUD del servidor MCP, bloqueo de *path traversal*, interpolación de prompts, loop de herramientas agnóstico del proveedor, traducción de mensajes de los 3 adaptadores y endpoints de FastAPI (incluyendo streaming SSE).
