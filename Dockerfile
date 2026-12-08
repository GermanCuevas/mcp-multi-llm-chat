# Stage 1: Build React frontend
FROM node:22-slim AS frontend-builder
WORKDIR /build
COPY web/package*.json ./
RUN npm install
COPY web/ ./
RUN npm run build

# Stage 2: Python FastAPI + MCP Server runtime (Hugging Face Spaces compatible)
FROM python:3.11-slim

RUN useradd -m -u 1000 user
WORKDIR /app

COPY pyproject.toml README.md ./
COPY core/ ./core/
COPY docs/ ./docs/
COPY main.py api.py mcp_client.py mcp_server.py ./
COPY --from=frontend-builder /build/dist ./web/dist

RUN pip install --no-cache-dir ".[all]" && chown -R user:user /app

USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1

EXPOSE 7860
CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-7860}"]
