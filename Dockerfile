# Single deployable service: React build is served by FastAPI. Works on Render's free Docker runtime.
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 STATIC_DIR=/app/static DOCS_DIR=/app/docs
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/corpus ./corpus
COPY docs ./docs
COPY --from=web /web/dist ./static
RUN useradd -m app
USER app
EXPOSE 10000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
