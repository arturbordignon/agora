# AGORA API image. Build from the repository root:
#   docker build -f deployments/docker/api.Dockerfile -t agora-api .
FROM ghcr.io/astral-sh/uv:0.9 AS uv

FROM python:3.12-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
# Build the virtualenv at its final path so script shebangs stay valid.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/agora
WORKDIR /src
COPY pyproject.toml uv.lock .python-version ./
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY packages/agent-sdk/pyproject.toml packages/agent-sdk/pyproject.toml
COPY packages/agent-sdk/src packages/agent-sdk/src
RUN uv sync --frozen --no-dev --package agora --no-install-project
COPY apps/api/agora apps/api/agora
RUN uv sync --frozen --no-dev --package agora --no-editable

FROM python:3.12-slim
RUN useradd --system --uid 10001 --home /nonexistent agora
COPY --from=build /opt/agora /opt/agora
ENV PATH=/opt/agora/bin:$PATH AGORA_CONFIG=/etc/agora/agora.toml PYTHONUNBUFFERED=1
USER agora
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
ENTRYPOINT ["agora"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8000"]
