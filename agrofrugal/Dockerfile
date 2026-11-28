# Build depuis la racine :
# docker build -f agrofrugal/Dockerfile -t agrofrugal:demo .

FROM python:3.12-slim AS builder

WORKDIR /build
COPY agrofrugal/requirements-runtime.txt ./requirements.txt
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEMO_MODE=true \
    REDIS_URL=redis://redis:6379/0 \
    FAQ_PATH=/app/data/faq_demo.json \
    MODEL_PATH=/app/models/distilbert-int8

WORKDIR /app

COPY --from=builder /wheels /wheels
COPY agrofrugal/requirements-runtime.txt ./requirements.txt
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels

RUN groupadd --system app && useradd --system --gid app app

COPY --chown=app:app agrofrugal/app.py ./app.py
COPY --chown=app:app agrofrugal/data/faq_demo.json ./data/faq_demo.json
COPY --chown=app:app shared/codecarbon_middleware.py ./shared/codecarbon_middleware.py

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
