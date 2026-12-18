# mini-MILO TinyShop sandbox image.
# Build context is the pristine TinyShop app:
#   docker build -f src/mini_milo/sandbox/Dockerfile -t mini-milo-tinyshop:latest \
#     src/mini_milo/environment/tinyshop
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

# Install dependencies first so this layer is cached across code changes.
COPY pyproject.toml ./
RUN pip install --no-cache-dir \
        "fastapi>=0.110" \
        "uvicorn>=0.29" \
        httpx \
        pytest

# The pristine app: the agent's starting workspace.
COPY app ./app
COPY tests ./tests

ENV PYTHONDONTWRITEBYTECODE=1
