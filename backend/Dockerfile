FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    # Keep the container venv OUTSIDE /app so the dev bind mount (./backend:/app)
    # never shadows it or overwrites the host's own backend/.venv.
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

# Dependencies first (cached layer), then the app code.
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-install-project
COPY ./app ./app
COPY ./scripts ./scripts
RUN uv sync --frozen

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
