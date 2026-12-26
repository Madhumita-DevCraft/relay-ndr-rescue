# RELAY architecture

RELAY turns a non-delivery report (NDR) into a customer decision and a verifiable courier action. The desk must be able to explain what changed, who approved it and what the transport management system (TMS) actually recorded. A scheduled retry alone cannot prove delivery.

[Run the application](README.md#local-service) · [Evaluator contract](#evaluator-contract) · [Data model](#postgresql-data-model) · [Release evidence](docs/release-checks.md)

## System and deployment

```mermaid
flowchart LR
  Browser["React desk and customer chat"] --> Edge
  Judge["Evaluation client"] --> Edge
  subgraph Host["Azure Linux VM"]
    Edge["Caddy HTTPS"] --> API["FastAPI and static assets"]
    subgraph Worker["Single API process"]
      API --> Service["Conversation service"]
      Service --> Policy["Rules and local classifier"]
      Timers["Timers and recovery"] --> Service
      Feed["Operator poller"] --> Transport["Paced TMS client"]
      Service --> Transport
      Service --> Demo["Simulated courier"]
    end
    Service <--> DB[(PostgreSQL)]
    Timers <--> DB
    Feed --> DB
    Demo <--> DB
  end
  Transport <--> Sandbox["External competition TMS"]
```

The [Dockerfile](Dockerfile) builds React and TypeScript with Vite and copies the bundle into a Python 3.11 image. One FastAPI origin serves the UI and JSON APIs. The browser polls for changes and can reuse unchanged views. SQLAlchemy and PostgreSQL 16 provide transactions, row locks and uniqueness across restarts. Alembic applies schema changes before Uvicorn starts.

The judging host runs Docker Compose on one Azure B2ats v2 VM in Indonesia Central. A static IP and Azure DNS name lead to Caddy. Only HTTP and HTTPS are open inbound. The host adds TLS, restart policies and persistent certificate storage to the [local stack](compose.yaml). PostgreSQL uses a named volume on the managed SSD. The encryption key must survive with the data. The API runs the scheduler and feed without a laptop or keep-alive requests.

## Three entry points

| Entry | Identity and courier | How a case starts |
|---|---|---|
| Public demo | New synthetic tenant and persistent [demo courier](relay/demo.py) | Eight seeded cases. The simulated PIN list is deliberately small |
| Operator desk | Shared operator secret and a dedicated sandbox key | Polling imports open reports. An operator explicitly opens a conversation |
| Evaluator | Supplied sandbox key and opaque conversation ID | Direct lookup of the requested shipment. No operator login or demo fallback |

### Evaluator contract

With `ENABLE_EVAL=true`, [relay/api.py](relay/api.py) accepts JSON with no custom authentication headers. The second call returns after the turn's synchronous work, including any immediate dispatch and verification attempt. A later reconciliation can still be necessary.

| POST path | Request | Successful response |
|---|---|---|
| `/api/eval/conversations` | `{"awb":"<shipment>","tms_api_key":"<sandbox key>"}` | `{"conversation_id":"<opaque>","messages":[{"text":"..."}]}` |
| `/api/eval/conversations/{id}/messages` | `{"text":"<customer turn>"}` | `{"messages":[{"text":"..."}]}` |

Messages are replies for this request. Silence returns an empty array. Treat the ID as private. Validation failures return a generic 422, unavailable cases 404 and temporary failures 503.

## From import to consent

1. **Ingest.** With both operator credentials configured, the feed runs [poll](relay/poll.py) and waits five minutes between scans. It follows open NDR pages of 50 until the next page is null, detects repeated pages and deduplicates report IDs. It can scan from page one up to three times if the distinct count differs from the reported total. Tenant-scoped upserts preserve existing case IDs.
2. **Open.** [Service.start](relay/service.py) looks up the open report by air waybill (AWB), reads the shipment and stores a snapshot. It reuses the case on repeated starts. Suppression takes priority. Conflicting reports or unsuitable shipment state go to review. Eligible cases receive a reason-specific opening and durable timers.
3. **Interpret.** A customer turn records the message and cancels pending silence timers. [Language selection](relay/language.py) uses native script, language cues and prior context for English, Hinglish, Hindi and Tamil. Consent retains the current language. Templates provide the actual replies.
4. **Collect.** [Policy](relay/policy.py) combines the current turn with the stored draft. Delivery slots cover today through three days ahead in India, excluding Sundays. A corrected address requires street details, landmark, city and a six-digit PIN. The external courier must report both validity and serviceability. An invalid PIN can be replaced without retyping the other fields.
5. **Review and confirm.** A change produces a fresh proposal. The browser can send its displayed revision to reject stale consent. The evaluator sends text only and uses current server state. Before dispatch the service rereads the shipment, checks action prerequisites and rechecks revision, ownership, state and suppression under a row lock. Web brand policy can divert a request to review.

### What the classifier does

The local classifier caches example vectors. It case-folds each word, adds boundary markers and counts character sequences of lengths 2, 3 and 4. Cosine similarity is the sparse dot product divided by the two vector norms. Each intent keeps its best example score. The winner needs a score of at least 0.48 and a lead greater than 0.12. Otherwise the model abstains.

The model can suggest a retry, prepaid conversion or address change and help route off-topic or financial requests. Explicit rules handle consent, negation, STOP and action validation. Address collection, consent and inputs flagged as sensitive bypass inference. No external language model receives chat text. `RELAY_MODEL=off` leaves the rules available. Short or unfamiliar phrases can still require clarification.

## Writes and recovery

The [HTTP client](relay/tms.py) shares a per-key request budget in one process. Attempts start at least 2.1 seconds apart, with a 2.6-second background interval. It honors Retry-After, applies randomized exponential backoff and allows up to four attempts per request. Ambiguous write failures trigger reconciliation rather than blind resubmission.

- **Before sending**, a transaction stores the operation UUID, consent event, revision, prior shipment and proposed payload. The same UUID becomes the courier idempotency key. A per-shipment process lock serializes ordinary turns. A database constraint also prevents duplicate operations for the same case, revision and action.
- **After sending**, [actions.py](relay/actions.py) checks for the requested state change, the unchanged timeline prefix and exactly one matching new event. A lost success response can therefore be verified by reading the shipment. A rejection leads to review. Ambiguous evidence stays uncertain.
- **After interruption**, [jobs.recover](relay/jobs.py) claims a due operation with a three-minute lease and reads the courier first. For ordinary writes, retry requires fewer than three recorded attempts, unchanged prior state and a still-valid action. It reuses the UUID. Inconclusive state can require manual review. Opt-out has a separate retry path and remains locally enforced.

The database and courier do not share a transaction. Duplicate protection depends on the courier honoring idempotency keys. Extra unrelated timeline events can force conservative review.

## PostgreSQL data model

The diagram shows the main relationships in [migrations 001–004](migrations/versions). A case belongs to a shipment through a composite foreign key. Child records use the case's separate unique ID.

```mermaid
erDiagram
  tenants ||--o{ shipments : scopes
  shipments ||--o{ cases : has
  cases ||--o{ timeline : records
  cases ||--o{ operations : requests
  timeline ||--o{ operations : authorizes
  cases ||--o{ jobs : schedules
  tenants ||--o{ suppressions : enforces
  tenants ||--o{ brands : configures
  tenants ||--o{ operators : defines
  tenants ||--o{ sessions : scopes
  operators o|--o{ sessions : uses
  cases o|--o{ sessions : grants
  tenants ||--o{ demo_parcels : simulates
```

| Records | Integrity rule |
|---|---|
| shipments, cases | Primary keys are (tenant, awb) and (tenant, ndr). Case ID and public web reference are independently unique |
| timeline, operations | Ordered sequence keys identify events. Consent references a timeline row. UUID identifies the operation. Unique (case_id, revision, action) |
| jobs, suppressions | One job per (case_id, kind). One suppression per (tenant, customer) |
| operators, sessions | Unique (tenant, role). A session refers to exactly one operator or one case |
| brands, demo_parcels, demo_effects | Brand policy and simulated parcels use tenant-scoped keys. A separate UUID primary key deduplicates simulated effects |

## Ownership, timers and privacy

The scheduler checks roughly every ten seconds. Due jobs use row locks with `SKIP LOCKED`. It rechecks ownership, revision, suppression and expiry before one reminder at 30 minutes and desk assignment at 90 minutes from opening. [Web controls](relay/web.py) distinguish waiting for staff from active takeover. Taking control cancels timers and advances the revision. Staff send approved replies. Release clears the old proposal.

STOP bypasses the ordinary shipment queue, records tenant-scoped customer suppression, silences matching cases and cancels pending timers. Courier opt-out follows without a chat acknowledgement. A request already in flight cannot be recalled. [Brand settings](relay/brands.py) control web opening tone, languages and actions. Evaluator conversations use the common policy independently of desk settings.

[Storage](relay/store.py) uses Fernet for private content and keyed fingerprints for lookups. Web bearer sessions expire after 12 hours. Customer links scope access to one case. Evaluator cases are excluded from desk queries. Scheduled cleanup clears expired courier credentials subject to pending work. The application logs request IDs and status codes and disables Uvicorn access logging. Protect the proxy, host secrets and database separately.

## Evidence and design trade-offs

[Metrics](relay/metrics.py) count reports by tenant and case, and corrections by distinct shipment. A confirmed return can resolve a case. A rescue requires delivery after intervention. The live report lacks downstream delivery and cost inputs, so actual rescue rate and cost per recovery remain unavailable. [Replay](tools/replay.py) uses an isolated database, simulated courier and fixed calendar. Compare actions, fields and side effects separately. All reported sets informed development. See [first-pass and regression results](docs/release-checks.md).

| Choice | Benefit and boundary | Next step |
|---|---|---|
| Local classifier and rules | Low CPU cost and no hosted inference. Limited paraphrase coverage | Evaluate independently labelled multilingual traffic |
| Polling and PostgreSQL jobs | Works with the available courier interface and survives restarts. Polling adds latency | Consider authenticated webhooks and dedicated workers |
| One process on one VM | Simple deployment and shared pacing. No host failover | Add tested off-host restores, distributed rate budgets and shipment coordination before replicas |
| Shared operator access | Straightforward pilot access. Limited accountability | Add individual identities, role checks, revocation and retention controls |
