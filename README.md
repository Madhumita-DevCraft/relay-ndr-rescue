# RELAY — Dellivery NDR Rescue

A pilot for a delivery desk. A local multilingual classifier and deterministic policy handle five failure reasons in English, Hinglish, Hindi and Tamil. The API collects an exact proposal, requires consent and checks the courier's timeline after dispatch. See [discovery](docs/discovery.md) and [verification](docs/verification.md).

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

## Try the desk

Open http://localhost:8048/ for an isolated eight-shipment simulation. Select the first conversation, open Customer view in a second tab and send a delivery date and slot. Take over in the desk, reply with an approved message and reload to check ownership. Resume automation before requesting a fresh proposal. A verified change updates Corrections. Try a separate case to see how STOP blocks further contact. Private customer links grant one case for 12 hours. Do not share them publicly.

The responsive UI uses React, Vite and TypeScript. The Docker build includes the frontend. For local UI development run `npm ci`, then `npm run dev` with Compose running. Verify the production build with `npm run build`. No application credentials belong in frontend environment variables.

To enable a separate authorized sandbox desk, inject OPS_TMS_KEY and an independent high-entropy OPS_SECRET of at least 24 characters into the API. Use a dedicated key separate from judging. Both variables enable periodic ingestion. Open individual conversations deliberately. No bulk contact occurs. Use the workspace menu to sign in over HTTPS or localhost. The operator secret is shared in this pilot. Rotate it before a rollout and replace it with individual staff accounts. The public simulation uses a persistent synthetic courier and cannot access the operator or evaluator tenants. ENABLE_DEMO=false disables new simulations.

Metrics cover all matching loaded cases within a single workspace. Synthetic records are labelled. Corrections count unique shipments, confirmed returns resolve cases, and a dash means there is no evidence for the requested measure. Desk and customer panels poll every three seconds when visible. Exact times are shown in India time. Human replies are restricted to reviewed templates.

## Development and checks

Use Python 3.11 in a virtual environment. With the Compose database running, create a separate test database once. Automated tests never use the application database. The courier in these tests is simulated.

```powershell
python -m pip install -r requirements.lock
docker compose exec -T db createdb -U relay relay_test
$env:DATABASE_URL = "postgresql+pg8000://relay:$env:POSTGRES_PASSWORD@127.0.0.1:55438/relay_test"
alembic upgrade head
ruff check .
ruff format --check .
mypy relay --check-untyped-defs
python -m pytest -q
```

Run `python tools/profile_pack.py PATH_TO_EXTRACTED_PACK` with the pack outside Git. For a read-only sandbox import restore DATABASE_URL to the application database (relay), inject TMS_KEY privately and run `python -m relay.poll` with the API stopped. Each scan starts at page one. Imports never send messages. Use only one process per key because rate limits and shipment locks are process-local.

## Evaluator preview

Set ENABLE_EVAL=true before startup only in a controlled environment. POST JSON to `/api/eval/conversations` with awb and tms_api_key from a disposable sandbox. Keep the returned conversation_id private. POST a text field to `/api/eval/conversations/{id}/messages`. Try “tomorrow evening” on a Monday and check the proposed date. Sending “yes” **writes to the sandbox**. Each response contains a messages array with text objects or no entries when suppressed.

PostgreSQL holds encrypted source data, turns, snapshots and credentials. Inactive credentials expire after 24 hours and are cleared on registration unless work is pending. A confirmed revision gets one UUID before dispatch. An uncertain write triggers a shipment read. If the expected timeline change cannot be verified the case stays blocked for review.

## How turns work

- relay/language.py classifies character n-grams against original local examples. For example, “move the drop to my new place” prompts for address details. RELAY_MODEL=off selects the rules-only fallback. No external model receives chat data.
- relay/policy.py parses supported phrases and ISO dates in India time. An amended slot needs another confirmation. Use a house number, street, landmark, city and serviceable PIN for address changes. A prepaid link is not proof of payment.
- relay/service.py serializes shipment turns and commits encrypted proposals, consent references and immutable operations before courier calls. STOP takes priority, persists customer suppression and cancels pending reminders. It returns no acknowledgement.
- With evaluator mode enabled, one scheduler checks durable jobs every ten seconds. Silence adds one reminder to the conversation timeline and assigns the desk at 30 and 90 minutes respectively, configurable in Compose. The clock starts at opening. A reply cancels the timers. The scheduler also reconciles expired operation leases. A dispatch retry reuses its UUID and body.
- Use synthetic shipments only. The desk supports takeover and per-brand opening tone, languages and actions. Hosted judging and downstream reporting remain pending. Keep one worker. Ambiguous or unsupported phrasing can require review.

## Offline evaluation

See [current results and reproduction steps](docs/day4.md) and the [original baseline](docs/evaluation.md). Keep the pilot pack, PIN map and raw output outside Git. Create relay_replay once like relay_test and change the database name in DATABASE_URL to relay_replay. Run migrations, then run the following with private paths. Output must be a new file.

```powershell
alembic upgrade head
python -m tools.replay $samplesPath $pinMapPath $outputPath
```

The PIN fixture is a JSON object mapping strings to serviceability booleans, for example `{"411021":true,"999999":false}`. Obtain independent results from the sandbox using both valid and serviceable flags. Unknown codes fail closed. Never derive this fixture from expected outcomes. No network access is needed during replay.
