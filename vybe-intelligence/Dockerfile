FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock README.md .python-version ./
RUN uv sync --locked --no-dev --no-editable
COPY app ./app
COPY data ./data
COPY artifacts ./artifacts
COPY benchmarks/real_artists_100.json ./benchmarks/
COPY vybe_collector ./vybe_collector
COPY scripts ./scripts
RUN install -d -o 10001 -g 10001 /app/private

ENV PATH="/app/.venv/bin:${PATH}"
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "app"]
