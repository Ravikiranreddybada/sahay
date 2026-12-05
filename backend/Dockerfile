# API + MCP servers image (same code; command selects the role)
FROM python:3.12-slim AS base
ARG BUILD_SHA=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 SAHAY_BUILD_SHA=${BUILD_SHA}
WORKDIR /app
COPY pyproject.toml ./
COPY requirements.lock ./
COPY sahay ./sahay
COPY model_servers ./model_servers
COPY migrations ./migrations
COPY data ./data
COPY evals ./evals
RUN pip install --require-hashes -r requirements.lock && pip install --no-deps . && useradd -u 10001 -m app && mkdir -p /app/var && chown -R app /app
USER app
EXPOSE 8000
ENV PORT=8000 WEB_CONCURRENCY=1
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('PORT','8000'))"
# PORT comes from the host (Render); WEB_CONCURRENCY is read by uvicorn (set 1 on small instances)
# The app decides which proxies may set X-Forwarded-For (SAHAY_TRUSTED_PROXY_CIDRS), so
# uvicorn must pass the real peer address through.
CMD ["sh", "-c", "exec uvicorn sahay.main:app --host 0.0.0.0 --port ${PORT} --no-proxy-headers --timeout-keep-alive 130 --timeout-graceful-shutdown 50"]
