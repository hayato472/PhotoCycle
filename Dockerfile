FROM python:3.12.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/app/data \
    PORT=8080

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libgomp1 \
        libstdc++6 \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system photocycle \
    && useradd --system --gid photocycle photocycle

COPY backend/requirements.txt /app/requirements.txt

RUN python -m pip install --no-cache-dir \
    -r /app/requirements.txt

COPY --chown=photocycle:photocycle \
    backend/src /app/backend/src

COPY --chown=photocycle:photocycle \
    data /app/data

USER photocycle

WORKDIR /app/backend

EXPOSE 8080

CMD ["sh", "-c", "exec python -m uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]