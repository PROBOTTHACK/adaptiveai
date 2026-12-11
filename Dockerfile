# AdaptiveAI: one image = API + built frontend. Build: docker compose build. Run: docker compose up -d (see README "Deploy").

# 1) Frontend build (the knowledge map imports backend/app/data/webdev_graph.json at build time)
FROM node:22-slim AS web
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json frontend/
RUN cd frontend && npm ci --no-audit --no-fund
COPY frontend frontend
COPY backend/app/data backend/app/data
RUN cd frontend && npm run build

# 2) API, serving the built frontend
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    SERVE_FRONTEND=/app/frontend/dist \
    DATABASE_URL=sqlite:////data/adaptiveai.db \
    LEARNED_DIR=/data/learned \
    LLM_TRACE=0 \
    LLM_TRACE_FILE=/data/logs/llm_trace.jsonl
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /src/frontend/dist /app/frontend/dist
RUN useradd --create-home --uid 10001 app && mkdir -p /data && chown app /data
USER app
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status != 200)"
# One worker on purpose: background jobs and the sign-in throttle live in this process.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
