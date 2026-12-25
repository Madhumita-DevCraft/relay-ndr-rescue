# Verification | foundation

Working mapping from supplied pilot materials. Confirm numbering and any additional bonus criteria against the full competition statement before release.

| Area | Code and checks | Demonstration and observed evidence | Status |
|---|---|---|---|
| M1 discovery | tools/profile_pack.py, discovery.md | Profile v1.1 externally. 2,000 events, 613 missing language preferences, 300 labelled cases, 130 turn sequences, nine actions, 11 PIN corrections | Draft |
| M2 TMS | relay/poll.py, store.py, tms.py, test_pages | 40 live pages matched 2,000 open reports. Re-ingesting stored records retained every ID. No chats started | Poll pass, scheduled scans pending |
| M3 conversation | service.turn, test_booking | Send ISO date and evening. Verify weekday and consent request | English unreachable only |
| M4 write-back | operations in migration 001, service.verified, test_booking | One fresh live case. No early booking. Confirm then repeat yes and replay identical key and body. One new REATTEMPT_SCHEDULED entry. Lost reply simulated separately | Re-attempt pass, other actions pending |
| M5 ops | timeline storage | Desk UI, takeover and outcome tracking pending | Pending |
| M6 safety | api.safe, test_disabled_and_redacted, test_booking | Invalid body returns generic 422. STOP suppresses local case replies. Remote suppression, other languages and safety suite pending | Partial |
| G1 evaluator | relay/api.py, test_booking | Start twice, compare IDs and inspect JSON. Local API with live sandbox checked for booking | Hosted check pending |
| G2 engineering | checks workflow, Dockerfile, Alembic | Run README checks on PostgreSQL and inspect readiness | Local foundation |
| Bonus serviceability | TMS.serves, test_pins | Simulated invalid, unserved, served and unavailable | Live pending |
| Bonus native scripts | No implementation yet | Hindi and Tamil dialogue checks pending | Pending |
| Bonus voice | No implementation | Requires approved recipient and provider | Deferred |

Booking evidence establishes a courier instruction only. Delivery, RTO improvement and savings remain unmeasured.
