FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" MODELS_DIR=/models
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --extra google --no-install-project
COPY src ./src
COPY samples ./samples
COPY config ./config
RUN uv sync --frozen --no-dev --extra google
RUN useradd -m app && mkdir -p /models && chown app /models
USER app
EXPOSE 8000
CMD ["sh", "-c", "ragbase serve --host 0.0.0.0 --port ${PORT:-8000}"]
