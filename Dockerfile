FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 HF_HOME=/opt/hf

WORKDIR /app
RUN useradd --system --create-home --uid 10001 app

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

COPY src/pharma_scm/retrieval/models.py /tmp/models.py
RUN uv run --no-sync python /tmp/models.py && rm /tmp/models.py && chmod -R a+rX /opt/hf

COPY src ./src
COPY sop ./sop
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev
RUN uv run --no-sync python -m pharma_scm.retrieval.index

ENV HF_HUB_OFFLINE=1
ENV OMP_NUM_THREADS=1
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

CMD ["uv", "run", "--no-sync", "uvicorn", "pharma_scm.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
