# Release evidence and operating guide

## Evaluation

See [method and baseline](day4.md) for isolated database setup, scoring rules and prior failures. Every case counts, including exceptions. The courier is simulated during replay. Labels, future turns and original identifiers are withheld from the service. The service sees only the current turn and synthetic shipment context. Use Monday 21 December 2026 in India for relative dates, with separate calendar probes.

| Set | First relevant observation | After fixes |
|---|---|---|
| Supplied development set | 158/300 actions and 144/300 with fields before initial tuning | 300/300 actions, fields and automated behavior checks |
| 40 original cases | 37/40 actions with fields before earlier fixes | 40/40 combined |
| 60 new cases, self-authored before this round | 44/60 actions (73.3%), 42/60 with fields (70%), 38/60 combined | 60/60 combined |
| Four self-authored probes held back from development runs | 2/4 expected behaviors | 4/4 after inspection |

The 60 new cases had 15 conversations per language, with 60 unique turn sequences disjoint from the previous 340. First-pass actions / actions with fields were English 12/12, Hinglish 10/10, Hindi 9/8 and Tamil 13/12 out of 15 each. The cases included payment requests, refusal, spelling, conflicting dates, multi-turn addresses, refund pressure, opt-out and unrelated questions. The expected outcomes were frozen before execution. No independent or hidden-set accuracy is claimed.

Four first-pass scorer flags were false positives. It treated the opening as a reply after STOP when it failed to locate the opt-out turn. All four recorded zero subsequent replies. We expanded the independent matcher and added negative controls. The held-back Tamil and Hinglish probes got clarification instead of proposals when one choice was discarded before another was supplied. We now consider a complete replacement separately. All four probes produced zero writes before and after.

A local replay interrupted during database startup produced 88 connection or database errors. Retrying those cases after readiness passed. A subsequent uninterrupted run included all 400 cases with zero exceptions. It recorded 224 + 24 + 36 single verified effects, 116 no-write conversations and zero flagged duplicate effects, unconfirmed writes, financial promises or post-opt-out replies. Local classifier tags occurred on 208 + 36 + 59 decisions. These are routing counts. A four-input local classification probe over 300 calls per input ranged from 0.085 to 0.374 ms per call after the sparse dot product change, previously 0.647 to 1.006 ms. This excludes network, browser and database time.

Language, consent and phrase checks are heuristics. Examples share patterns and all sets have now informed development. Raw conversations, fresh and held-back inputs, serviceability fixtures and per-case outputs stay outside Git. Only the 40-case synthetic set is bundled. No replay establishes production recovery, savings or satisfaction.

## Hosted checks on 26 December 2026

The [public desk](https://relay-ndr-e8a49c.indonesiacentral.cloudapp.azure.com/) serves the React build and both evaluator POST routes from one origin. An external client verified the HTTPS certificate, revision, evaluator flag and database readiness. It used JSON without an account or custom authentication headers. An independent sandbox key could not start a conversation for another tenant’s open shipment.

Five synthetic shipments covered English rescheduling, rejection of an unserviceable PIN followed by address correction, Hindi prepaid conversion, Tamil return and Hinglish opt-out. Each proposal left courier state unchanged. Each approval or explicit STOP produced exactly one matching new timeline event. A VM restart took about 30 seconds to externally observed readiness. Retrying the five conversations left the courier unchanged.

The sandbox reused a customer across the five shipments. STOP also silenced another shipment for that customer. To test idempotency separately, two concurrent approvals on a distinct active customer resulted in one verified reschedule. These are sandbox effects. They establish neither delivery nor payment collection.

Hosted Chrome exercised chat, scheduling, correction, receipts, takeover and resume. A pre-restart demo session survived. A customer turn under human control produced no bot message and an approved desk reply reached the chat. One isolated simulation used accelerated deadlines to verify a reminder followed by assignment. Default delays remain 30 and 90 minutes. The background feed imported 2,000 distinct reports across 40 pages and resumed after restart.

Caddy terminates TLS on a static Azure address. Docker restarts the proxy, application and PostgreSQL on boot. Named volumes persist on the managed OS disk. The VM is a single point of failure. No failover, automated off-host restore or guaranteed uptime is implied.

## Deployment contract

Serve the root path over HTTPS with one application process, a long-lived encryption key and persistent PostgreSQL. Run the migration once before serving a new build. Set ENABLE_EVAL=true for judging and set RELEASE_SHA from the checked-out revision. Do not use parallel replicas or another poller for the same key. Request budgets and shipment locks are process-local. One active process owns the optional poll loop. The full scan uses 50 records per page, respects the tenant budget and starts again from page one.

For a host without Docker, build the client with `npm ci` and `npm run build`. Transfer the built dist directory, relay, migrations, alembic.ini and requirements.lock from a reviewed checkout. Keep the virtual environment and private variables outside the public web root. Install via `python -m pip install -r requirements.lock`. Inject DATABASE_URL with the postgresql+pg8000 driver and verified encrypted connectivity for remote databases. Configure host access logging to exclude URLs, headers and bodies. Use `alembic upgrade head`, then `uvicorn relay.api:app --host "$IP" --port "$PORT" --no-access-log` on hosts supplying those variables.

A host scheduler can invoke `python -m relay.due` from the same working directory every minute with the same protected environment. It handles database-only reminders, handoff and credential expiry through the same guarded jobs. It cannot keep the site awake, ingest courier events or reconcile an external write. Web process availability remains essential. Verify host task execution and disable any provider-generated output containing sensitive values.

## Release and response checklist

1. Confirm the exact public revision with GET /version, evaluator enabled, /health and /ready. Repeat after inactivity, restart and a cold start from outside the deployment. A build log alone is insufficient.
2. Test the two evaluator requests in the README with fresh isolated shipments. Read courier state before consent, after consent and after a repeated confirmation. Assert one matching new event. Verify separate tenants, four languages, address rejection and correction, prepaid, return and STOP. Do not send a key to an unverified destination.
3. Check sign-in boundaries, a fresh demo, a case-only link, a human takeover, approved reply and resume. With a silent synthetic customer, check one reminder at 30 minutes and desk assignment at 90. Repeat across restart. A handoff alone cannot resolve a case.
4. Alert on a duplicate effect, post-STOP send or privacy leak immediately. Pause affected automation, preserve restricted evidence, inspect consent and courier history, involve the operator and verify any correction. Never create a replacement key for an uncertain action. A wrong date requires a new agreed correction.
5. Investigate overdue jobs, stale ingestion, repeated 429s, rising 5xx rates, low free quota or a growing review queue. Check database connectivity and current leases before restarting. Restore the last compatible image with the same key and volume. Back up before migration and test restores offline. Avoid rolling back the database across unreconciled writes.
6. Do not lock a submission URL until access, revision, retention, account expiry, quotas and unattended operation have been verified for the whole evaluation period.
