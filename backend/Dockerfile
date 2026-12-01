FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHON_VERSION=3.12
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/requirements-models.txt ./
ARG WITH_MODELS=0
RUN pip install --no-cache-dir -r requirements.txt \
    && if [ "$WITH_MODELS" = "1" ]; then pip install --no-cache-dir -r requirements-models.txt; fi
COPY backend ./backend
COPY alembic.ini .
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata INIT_DB=0
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
