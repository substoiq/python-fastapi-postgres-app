FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first: this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY shop_api ./shop_api

# Do not run as root.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# 1. Create missing tables (once, before the workers start).
# 2. Start uvicorn, an ASGI server. PostgreSQL handles many connections at
#    once, so several worker processes are fine.
CMD ["sh", "-c", "python -m shop_api.cli init-db && exec uvicorn shop_api.main:app --host 0.0.0.0 --port 8000 --workers 2"]
