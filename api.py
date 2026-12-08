import asyncio
from collections import defaultdict, deque
import json
import os
from pathlib import Path
import sys
import time
from contextlib import AsyncExitStack, asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.cli_chat import CliChat
from core.tools import ToolManager
from main import build_llm_provider
from mcp_client import MCPClient

load_dotenv()


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)


class ChatResponse(BaseModel):
    response: str
    resources: list[str]


def _active_model_name(provider_name: str) -> str:
    if provider_name == "gemini":
        return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    if provider_name == "openai":
        return os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    if provider_name == "anthropic":
        return os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
    return "unknown"


def _extract_status_code(exc: Exception) -> int:
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and 100 <= val < 600:
            return val
    return 500


@asynccontextmanager
async def lifespan(app: FastAPI):
    provider_name = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    llm_provider = build_llm_provider()

    async with AsyncExitStack() as stack:
        doc_client = await stack.enter_async_context(
            MCPClient(command=sys.executable, args=["mcp_server.py"])
        )
        app.state.chat = CliChat(
            doc_client=doc_client,
            clients={"doc_client": doc_client},
            llm_provider=llm_provider,
        )
        app.state.chat_lock = asyncio.Lock()
        app.state.provider_name = provider_name
        app.state.model_name = _active_model_name(provider_name)
        app.state.llm_status = {"code": 200, "ok": True, "message": "Ready"}
        yield


app = FastAPI(title="MCP Multi-LLM Chat API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "15"))
_ip_hits: dict[str, deque[float]] = defaultdict(deque)


def _check_rate_limit(request: Request) -> None:
    if RATE_LIMIT_PER_MIN <= 0:
        return
    forwarded = request.headers.get("x-forwarded-for")
    client_ip = (
        forwarded.split(",")[0].strip()
        if forwarded
        else (request.client.host if request.client else "local")
    )
    now = time.monotonic()
    hits = _ip_hits[client_ip]
    while hits and now - hits[0] > 60.0:
        hits.popleft()
    if len(hits) >= RATE_LIMIT_PER_MIN:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded ({RATE_LIMIT_PER_MIN} requests/min). Please wait a moment.",
        )
    hits.append(now)


def _get_chat(request: Request) -> CliChat:
    chat = getattr(request.app.state, "chat", None)
    if chat is None:
        raise HTTPException(status_code=503, detail="Chat service is not initialized")
    return chat


@app.get("/api/health")
async def health(request: Request):
    return {
        "status": "ok",
        "provider": getattr(request.app.state, "provider_name", "unknown"),
        "model": getattr(request.app.state, "model_name", "unknown"),
        "llm_status": getattr(
            request.app.state,
            "llm_status",
            {"code": 200, "ok": True, "message": "Ready"},
        ),
    }


@app.post("/api/health/ping")
async def ping_llm(request: Request):
    _check_rate_limit(request)
    from core.llm.base import ChatMessage

    chat = _get_chat(request)
    try:
        chat.llm_provider.chat([ChatMessage(role="user", content="Reply with OK")])
        status = {"code": 200, "ok": True, "message": "OK"}
    except Exception as exc:
        code = _extract_status_code(exc)
        status = {"code": code, "ok": False, "message": str(exc)}

    request.app.state.llm_status = status
    return status


@app.get("/api/resources")
async def list_resources(request: Request):
    chat = _get_chat(request)
    resources = await chat.list_docs_ids()
    return {"resources": resources}


@app.get("/api/resources/{doc_id}")
async def read_resource(doc_id: str, request: Request):
    chat = _get_chat(request)
    try:
        content = await chat.get_doc_content(doc_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"doc_id": doc_id, "content": content}


@app.get("/api/prompts")
async def list_prompts(request: Request):
    chat = _get_chat(request)
    prompts = await chat.list_prompts()
    return {
        "prompts": [
            {
                "name": p.name,
                "description": p.description or "",
                "arguments": [arg.name for arg in (p.arguments or [])],
            }
            for p in prompts
        ]
    }


@app.get("/api/tools")
async def list_tools(request: Request):
    chat = _get_chat(request)
    tools = await ToolManager.get_all_tools(chat.clients)
    return {
        "tools": [
            {
                "name": t.name,
                "description": t.description,
                "parameters": list((t.input_schema.get("properties") or {}).keys()),
            }
            for t in tools
        ]
    }


@app.post("/api/chat", response_model=ChatResponse)
async def send_chat(payload: ChatRequest, request: Request):
    _check_rate_limit(request)
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    chat = _get_chat(request)
    lock: asyncio.Lock = request.app.state.chat_lock

    async with lock:
        try:
            response_text = await chat.run(message)
            resources = await chat.list_docs_ids()
            request.app.state.llm_status = {"code": 200, "ok": True, "message": "OK"}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            code = _extract_status_code(exc)
            request.app.state.llm_status = {
                "code": code,
                "ok": False,
                "message": str(exc),
            }
            raise HTTPException(status_code=code, detail=str(exc)) from exc

    return ChatResponse(response=response_text, resources=resources)


@app.post("/api/chat/stream")
async def stream_chat(payload: ChatRequest, request: Request):
    _check_rate_limit(request)
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    chat = _get_chat(request)
    lock: asyncio.Lock = request.app.state.chat_lock

    async def event_generator():
        queue: asyncio.Queue[dict | None] = asyncio.Queue()

        async def on_event(event: dict) -> None:
            await queue.put(event)
            await asyncio.sleep(0)

        async def runner() -> None:
            async with lock:
                try:
                    response_text = await chat.run(message, on_event=on_event)
                    resources = await chat.list_docs_ids()
                    status = {"code": 200, "ok": True, "message": "OK"}
                    request.app.state.llm_status = status
                    await queue.put(
                        {
                            "stage": "final",
                            "response": response_text,
                            "resources": resources,
                            "status_code": 200,
                        }
                    )
                except Exception as exc:
                    code = _extract_status_code(exc)
                    status = {"code": code, "ok": False, "message": str(exc)}
                    request.app.state.llm_status = status
                    await queue.put(
                        {
                            "stage": "error",
                            "status_code": code,
                            "detail": str(exc),
                        }
                    )
                finally:
                    await queue.put(None)

        task = asyncio.create_task(runner())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
        finally:
            await task

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/reset")
async def reset_chat(request: Request):
    chat = _get_chat(request)
    lock: asyncio.Lock = request.app.state.chat_lock
    async with lock:
        chat.messages.clear()
    return {"status": "ok"}


WEB_DIST_DIR = Path(__file__).resolve().parent / "web" / "dist"
if WEB_DIST_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(WEB_DIST_DIR), html=True),
        name="frontend",
    )
