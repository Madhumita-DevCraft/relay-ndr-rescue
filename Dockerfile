FROM python:3.11-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY relay relay
COPY migrations migrations
COPY alembic.ini .
USER 10001
CMD ["sh","-c","alembic upgrade head && exec uvicorn relay.api:app --host 0.0.0.0 --no-access-log"]
