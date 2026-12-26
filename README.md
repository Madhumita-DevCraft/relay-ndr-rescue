# RELAY — Delivery NDR Rescue

RELAY helps a delivery desk act on a failed attempt while the customer can still change the outcome. A private web chat collects an eligible slot, corrected address, prepaid choice or return request. The desk can take over, review consent and inspect the courier evidence for each change.

[Open the live desk](https://relay-ndr-e8a49c.indonesiacentral.cloudapp.azure.com/) · [Readiness](https://relay-ndr-e8a49c.indonesiacentral.cloudapp.azure.com/ready) · [Revision and evaluator status](https://relay-ndr-e8a49c.indonesiacentral.cloudapp.azure.com/version)

Open Customer view on a synthetic case to try the chat. For automated evaluation use the same HTTPS origin with the POST routes below. See [discovery](docs/discovery.md), [verification matrix](docs/verification.md) and [release checks](docs/release-checks.md).

![Synthetic rescue desk showing the conversation, consent and verified courier simulation](docs/desk.png)

## Demo access and test login

The live desk opens anonymously with eight synthetic shipments. No test username, password or courier key is required. Choose **Demo workspace → New demo** to reset the exercise. Use invented data only. Operator sign-in is optional and restricted to authorized staff. See [Workspace access](#workspace-access).

### Follow one delivery

1. Search for Asha in a new demo, open **Customer view** and choose a day and time. The date picker uses India time and excludes Sundays.
2. Select **Review delivery**. Read the exact recap or change the slot. Only a fresh confirmation authorizes a write.
3. Confirm, then compare the receipt in both views. Open **Outcomes** to distinguish accepted corrections from deliveries. Delivery evidence and real costs are unavailable.
4. On another open report, try **Take over**, send an approved reply and **Resume automation**. Send STOP from the customer tab to end contact.

<p>
<img src="docs/schedule.png" width="300" alt="Customer choosing a delivery window before review">
<img src="docs/receipt.png" width="300" alt="Confirmed simulated reschedule and receipt">
</p>

## Feature status

| Requirement | Status | What to inspect |
|---|---|---|
| M1 Discovery | Complete | [Workflow, scope, risks and metric definitions](docs/discovery.md) |
| M2 Transport management system (TMS) | Implemented | Paginated polling, paced requests, retries and reconciliation |
| M3 Conversation | Implemented | Four languages, address and slot corrections, prepaid, refusal, consent and reminders |
| M4 Write-back | Implemented | Compare the proposed action, confirmation, receipt and shipment timeline |
| M5 Operations | Implemented with data limits | Filters, human takeover, templates and outcomes. Delivered recovery requires a downstream feed |
| M6 Safety | Implemented | Local processing, limited logs, STOP suppression and financial promise restrictions |
| G1 Evaluation and cost | Partial | Offline replay and tested cost arithmetic. No measured cost per delivered rescue |
| G2 Brand configuration | Implemented | Opening tone, languages and permitted actions in the web workspace |
| Bonus: PIN serviceability | Implemented | Evaluator checks the courier. Demo accepts only 411021, 560034 and 400050 |
| Bonus: native scripts | Implemented | Try Nila in Tamil and Rohan in Hindi |
| Bonus: outbound voice | Deferred | No phone calls |

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model, failure recovery, Azure topology and engineering trade-offs.

```mermaid
flowchart LR
  Chat[Customer link] --> Web[React desk and chat]
  Desk[Operator] --> Web
  Web --> API[FastAPI]
  Judge[Evaluation client] --> API
  API --> Turns[Conversation service]
  Turns --> Model[Local intent classifier]
  Turns --> Policy[Validation and consent]
  Turns <--> DB[(PostgreSQL)]
  Turns --> Courier[Rate-limited TMS client]
  Jobs[Timers and recovery] <--> DB
  Jobs --> Turns
  Feed[Optional poller] --> Courier
  Feed --> DB
  Courier --> TMS[Sandbox]
```

FastAPI serves the Vite production bundle and both JSON routes from one origin. React and TypeScript share the same receipt states. PostgreSQL row locks, uniqueness and durable jobs let a single worker recover across restarts. An in-process character n-gram classifier needs no GPU or inference credentials. The model can suggest an intent. Deterministic policy and explicit consent control mutations. The demo uses a separate persistent simulated courier.

## Local service

Clone the repository and open its root in PowerShell with Docker and Compose v2 running. Use [.env.example](.env.example) as the configuration reference. Either set the shell variables below or copy the template to an untracked `.env` and fill in the two required values privately. Shell values override Compose file defaults. For the Python checks below, keep both variables available in the shell.

Use Docker Compose with a fresh PostgreSQL 16 volume. From PowerShell in the repository set two private values for the shell. Keep them in a secret manager for later runs with the same volume. Generate them **once**.

```powershell
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:RELAY_KEY = docker run --rm python:3.11-slim python -c "import base64,secrets;print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
docker compose up -d --build
Invoke-RestMethod http://localhost:8048/health
Invoke-RestMethod http://localhost:8048/ready
```

Allow the first migration to finish. When readiness returns true, open `http://localhost:8048/`. The image migrates before starting one FastAPI worker. Readiness requires the operations table. For a dedicated host supply DATABASE_URL (postgresql+pg8000), RELAY_KEY and port 8000 with a persistent database and HTTPS. Keep access logs and body capture off. The public instance uses a single Linux VM, Caddy for HTTPS, a persistent PostgreSQL volume and automatic Docker restarts.

## Workspace access

Each demo starts with eight synthetic shipments. Private customer links grant one case for 12 hours. Do not share them publicly.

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

## Evaluation API

Set ENABLE_EVAL=true before startup only in a controlled environment. POST JSON to `/api/eval/conversations` with awb and tms_api_key from a disposable sandbox. Keep the returned conversation_id private. POST a text field to `/api/eval/conversations/{id}/messages`. Try “tomorrow evening” on a Monday and check the proposed date. Sending “yes” **writes to the sandbox**. Each response contains a messages array with text objects or no entries when suppressed.

PostgreSQL holds encrypted source data, turns, snapshots and credentials. Inactive credentials expire after 24 hours and are cleared on scheduled cleanup unless work is pending. A confirmed revision gets one UUID before dispatch. An uncertain write triggers a shipment read. If the expected timeline change cannot be verified the case stays blocked for review.

| Request | Example body | Success shape |
|---|---|---|
| POST `/api/eval/conversations` | `{"awb":"<sandbox AWB>","tms_api_key":"<disposable key>"}` | `{"conversation_id":"<opaque>","messages":[{"text":"..."}]}` |
| POST `/api/eval/conversations/{id}/messages` | `{"text":"Tuesday evening"}` | `{"messages":[{"text":"..."}]}` |

Use JSON directly. No desk login or custom authorization header is required. STOP returns `{"messages":[]}`. Never log evaluator bodies or share conversation IDs.

## Environment

| Variable | Purpose |
|---|---|
| POSTGRES_PASSWORD | Local Compose database password |
| DATABASE_URL | Required PostgreSQL URL for standalone API and migrations, supplied internally by Compose |
| RELAY_KEY | Stable private Fernet key for encryption and keyed identifiers |
| ENABLE_EVAL | Default false. Must be true on the verified judging host |
| ENABLE_WEB, ENABLE_DEMO | Default true. Web routes and new synthetic sessions respectively |
| RELAY_MODEL | local by default. off disables classifier routing |
| OPS_SECRET, OPS_TMS_KEY | Optional operator access and dedicated ingestion credentials |
| TMS_KEY | Standalone poll command only |
| REMINDER_MINUTES, HANDOFF_MINUTES | Defaults 30 and 90 from opening |
| PORT, RELEASE_SHA | Container port defaults to 8000. Set revision metadata from the deployed Git commit |

Standalone variables must reach the API process. Compose passes the variables listed in compose.yaml. GET /version reports the configured revision and evaluator flag. Verify both against the running deployment.

## How turns work

- relay/language.py classifies character n-grams against original local examples. For example, “move the drop to my new place” prompts for address details. RELAY_MODEL=off selects the rules-only fallback. No external model receives chat data.
- relay/policy.py parses supported phrases and ISO dates in India time. An amended slot needs another confirmation. Use a house number, street, landmark, city and serviceable PIN for address changes. A prepaid link is not proof of payment.
- relay/service.py serializes shipment turns and commits encrypted proposals, consent references and immutable operations before courier calls. STOP takes priority, persists customer suppression and cancels pending reminders. It returns no acknowledgement.
- With evaluator mode enabled, one scheduler checks durable jobs every ten seconds. Silence adds one reminder to the conversation timeline and assigns the desk at 30 and 90 minutes respectively, configurable in Compose. The clock starts at opening. A reply cancels the timers. The scheduler also reconciles expired operation leases. A dispatch retry reuses its UUID and body.
- Use synthetic shipments only. The desk supports takeover and per-brand opening tone, languages and actions. Downstream delivery and actual cost feeds remain unavailable. Keep one worker. Ambiguous or unsupported phrasing can require review.

## Reliability and privacy

Before dispatch, RELAY stores a UUID and encrypted payload tied to the confirmed revision. Retries reuse that UUID as Idempotency-Key. A missing acknowledgement triggers a read. Verification requires a matching state change and one corresponding new timeline event. Ambiguous results stay under review. An exact-once guarantee depends on the courier honoring its contract.

Credentials, source records, payloads and messages are encrypted at rest. Logs use random request identifiers and response codes. Chat data stays in the local process. Customer links are scoped to one case and omit internal operations. Configure the upstream proxy to avoid logging private URLs. STOP takes precedence over takeover and cancels pending reminders.

## Offline evaluation

The final local regression matched 300/300 supplied cases, 40/40 earlier original cases and 60/60 new cases. The new cases first scored 44/60 actions and 42/60 with fields. Four release probes first passed 2/4, then 4/4. All sets influenced development. [Method, limitations and failure analysis](docs/release-checks.md).

## Reproduce

See [current results and reproduction steps](docs/day4.md) and the [original baseline](docs/evaluation.md). Keep the pilot pack, PIN map and raw output outside Git. Create relay_replay once like relay_test and change the database name in DATABASE_URL to relay_replay. Run migrations, then run the following with private paths. Output must be a new file.

```powershell
alembic upgrade head
python -m tools.replay $samplesPath $pinMapPath $outputPath
```

The PIN fixture is a JSON object mapping strings to serviceability booleans, for example `{"411021":true,"999999":false}`. Obtain independent results from the sandbox using both valid and serviceable flags. Unknown codes fail closed. Never derive this fixture from expected outcomes. No network access is needed during replay.

## AI USAGE LOG

OpenAI Codex assisted throughout the five-day build. Its work included planning, generating code, running checks, interpreting failures and revising the implementation.

| Stage | Codex contribution | How the work was checked |
|---|---|---|
| Discovery and design | Analyzed the pilot materials, drafted scope and proposed the database, API and worker boundaries | Profiled event counts and repeated conversations against the supplied data |
| Implementation | Generated and revised Python services, migrations, React components and responsive styling | Ran migrations, static checks, automated tests, production builds and Chrome workflows |
| Testing and debugging | Generated conversation cases and tests for duplicate confirmation, lost responses, takeover and STOP | Compared proposals, operation counts and courier timelines. Checked concurrent consent separately from customer suppression |
| Evaluation | Built replay tooling, froze additional cases and refined parsing and scoring | Four initial STOP flags counted an earlier greeting. Inspection showed no later replies. The scorer gained negative controls. First-pass results remain in [release checks](docs/release-checks.md) |
| Documentation and deployment | Drafted technical documentation, configured the Azure host and checked the deployed service | An initial 502 exposed root-only permissions on public source files. After correcting access, external checks covered HTTPS, evaluator requests and VM restart recovery |

Codex also authored evaluation examples, so scores after tuning measure regression coverage. They cannot establish independent accuracy. At runtime RELAY uses a small local character n-gram classifier with deterministic policy and response templates. It makes no Codex or hosted LLM inference calls. The classifier cannot authorize a courier action.

## Known limitations and next steps

The classifier has a small vocabulary and can miss paraphrases or code switches. Obtain independently reviewed traffic before estimating generalization. Operator access is shared in this pilot. Production needs individual identities, session revocation, retention controls, abuse limits, monitored backups and distributed coordination before horizontal scaling. Add authenticated delivery, cost and first-retry feeds before estimating incremental impact. Outbound voice is deferred.
