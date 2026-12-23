# BSTOM server image. Build and run with `docker compose up -d --build` (see docker-compose.yml and README).
# The browser bundle in static/ is already built and committed, so no Node step is needed here.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data

WORKDIR /app
COPY requirements-lock.txt .
RUN pip install --no-cache-dir -r requirements-lock.txt

COPY bstom ./bstom
COPY static ./static

# Run as a plain user; tables, visitors, credits and the visitor cookie key live in /app/data (a volume).
RUN useradd --create-home --uid 10001 bstom && mkdir -p /app/data && chown bstom /app/data
USER bstom

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/config', timeout=4)"
CMD ["uvicorn", "bstom.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
