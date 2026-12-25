# Verification | foundation

The target path is polling → shared conversation service → WhatsApp-style web chat → courier write-back → operator console. Points below are rubric weights. They are not earned scores.

| Area | Code and checks | Demonstration and observed evidence | Status |
|---|---|---|---|
| M1 discovery (10) | tools/profile_pack.py, discovery.md | Profile v1.1 externally. 2,000 events, 613 missing language preferences, 300 labelled cases, 130 turn sequences, nine actions, 11 PIN corrections | Two-page print check passed |
| M2 TMS (15) | relay/poll.py, store.py, tms.py, test_pages | 40 live pages matched 2,000 open reports. Re-ingesting stored records retained every ID. No chats started | Poll pass, scheduled scans pending |
| M3 conversation (20) | service.turn, test_booking | Send ISO date and evening. Verify weekday and consent request | English unreachable only |
| M4 write-back (15) | operations in migration 001, service.verified, test_booking | One fresh live case. No early booking. Confirm then repeat yes and replay identical key and body. One new REATTEMPT_SCHEDULED entry. Lost reply simulated separately | Re-attempt pass, other actions pending |
| M5 ops (15) | timeline storage | Desk UI, takeover and outcome tracking pending | Pending |
| M6 safety (10) | api.safe, test_disabled_and_redacted, test_booking | Invalid body returns generic 422. STOP suppresses local case replies. Remote suppression, other languages and safety suite pending | Partial |
| G1 evaluation and economics | Planned offline adapter and ops metrics | Replay 300 cases, measure observed outcomes and report incremental rupees per confirmed delivered recovery | Days 2–4 |
| G2 brand settings | Planned ops settings | Change tone, permitted actions and languages without weakening safety | Day 3 |
| Required evaluator | relay/api.py, test_booking | Start twice, compare IDs and inspect JSON. Local API with live sandbox checked for booking | Hosted check pending |
| Engineering (15) | checks workflow, Dockerfile, Alembic | Run README checks on PostgreSQL and inspect readiness | Local foundation |
| Bonus serviceability | TMS.serves, test_pins | Simulated invalid, unserved, served and unavailable | Live pending |
| Bonus native scripts | No implementation yet | Hindi and Tamil dialogue checks pending | Pending |
| Bonus voice | No implementation | Requires approved recipient and provider | Deferred |

## Release checks

- Day 2 covers all five reasons, structured consent, slot, landmark, PIN, prepaid, refusal, abuse, one reminder, suppression, local interpretation and retry safety.
- Day 3 connects live filters, takeover, full shipment history, contacted and resolved counts, rescued percentage and resolution time to the same service.
- Day 4 measures unseen turns in four languages, ambiguous writes and private-data canaries. Compare cost with actual delivered results where available.
- Day 5 checks a clean install, public repository created after unlock, HTTPS, documentation and both exact POST routes from the README with evaluator mode enabled. Verify courier state after each response, including a lost acknowledgement.
- Up to 30 bonus points depend on working live features. No individual point split is assumed. Prioritise PIN checks and native script. Voice requires explicit permission for a compliant no-reply recipient.
- Walkthrough rehearsal covers ownership of a wrong date, scope decisions and a controlled first week with safety stop conditions.

Booking evidence establishes a courier instruction only. Delivery, RTO improvement and savings remain unmeasured.
