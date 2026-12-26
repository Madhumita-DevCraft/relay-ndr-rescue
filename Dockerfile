FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json vite.config.ts index.html ./
COPY ui ui
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY relay relay
COPY migrations migrations
COPY alembic.ini .
COPY --from=frontend /build/dist dist
USER 10001
CMD ["sh","-c","alembic upgrade head && exec uvicorn relay.api:app --host 0.0.0.0 --port \"${PORT:-8000}\" --no-access-log"]
