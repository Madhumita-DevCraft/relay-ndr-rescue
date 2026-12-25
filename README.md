# RELAY — Dellivery NDR Rescue

An early pilot for a delivery desk. The first path handles an unreachable customer, confirms a delivery slot in English and verifies a single courier instruction. See [discovery](docs/discovery.md) and [verification](docs/verification.md).

## Local service

Use Docker Compose with a fresh PostgreSQL 16 volume. From PowerShell in the repository set two private values for the shell. Keep them in a secret manager for later runs with the same volume. Generate them **once**.

```powershell
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:RELAY_KEY = docker run --rm python:3.11-slim python -c "import base64,secrets;print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
docker compose up -d --build
Invoke-RestMethod http://localhost:8048/health
Invoke-RestMethod http://localhost:8048/ready
```

The image migrates before starting one FastAPI worker. Readiness requires the operations table. For a dedicated host supply DATABASE_URL (postgresql+pg8000), RELAY_KEY and port 8000 with a persistent database and HTTPS. Keep access logs and body capture off. No hosted instance verified yet.

## Development and checks

Use Python 3.11 in a virtual environment, the shell values above and a dedicated local test database. Tests insert synthetic rows and use a simulated courier.

```powershell
python -m pip install -r requirements.lock
$env:DATABASE_URL = "postgresql+pg8000://relay:$env:POSTGRES_PASSWORD@127.0.0.1:55438/relay"
alembic upgrade head
ruff check .
ruff format --check .
mypy relay --check-untyped-defs
python -m pytest -q
```

Run `python tools/profile_pack.py PATH_TO_EXTRACTED_PACK` with the pack outside Git. For a read-only sandbox import inject TMS_KEY privately and run `python -m relay.poll` with the API stopped. Each scan starts at page one. Imports never send messages. Use only one process per key because rate limits and shipment locks are process-local.

## Evaluator preview

Set ENABLE_EVAL=true before startup only in a controlled environment. POST JSON to `/api/eval/conversations` with awb and tms_api_key from a disposable sandbox. Keep the returned conversation_id private. POST a text field to `/api/eval/conversations/{id}/messages`. Try “tomorrow evening” on a Monday and check the proposed date. Sending “yes” **writes to the sandbox**. Each response contains a messages array with text objects or no entries when suppressed.

PostgreSQL holds encrypted source data, turns, snapshots and credentials. Inactive credentials expire after 24 hours and are cleared on registration unless work is pending. A confirmed revision gets one UUID before dispatch. An uncertain write triggers a shipment read. If the expected timeline change cannot be verified the case stays blocked for review.

This milestone has no AI, customer UI, desk, automatic crash recovery or remote opt-out yet. Use synthetic shipments only.
