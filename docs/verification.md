# Verification | delivery engine

The target path is polling → shared conversation service → WhatsApp-style web chat → courier write-back → operator console. Points below are rubric weights. They are not earned scores.

| Area | Code and checks | Demonstration and observed evidence | Status |
|---|---|---|---|
| M1 discovery (10) | tools/profile_pack.py, discovery.md | Profile v1.1 externally. 2,000 events, 613 missing language preferences, 300 labelled cases, 130 turn sequences, nine actions, 11 PIN corrections | Two-page print check passed |
| M2 TMS (15) | relay/poll.py, store.py, tms.py, test_pages | 40 live pages matched 2,000 open reports. Re-ingesting stored records retained every ID. No chats started | Manual poll verified, optional configured scheduler pending host check |
| M3 conversation (20) | policy.decide, language.classify, test_languages | Change an offered morning to afternoon. Confirm again. Silence adds a reminder then a desk assignment | Four languages tested locally |
| M4 write-back (15) | operations in migration 001, service.verified, test_booking | One fresh live case. No early booking. Confirm then repeat yes and replay identical key and body. One new REATTEMPT_SCHEDULED entry. Lost reply simulated separately | Five actions verified in sandbox. See evaluation.md |
| M5 ops (15) | relay/web.py, ui/main.tsx, test_web | Filter the inbox, open Customer view, take over and reload, respond and release. Confirm corrections update | Local browser pass. Delivered outcomes unavailable |
| M6 safety (10) | api.safe, test_disabled_and_redacted, test_booking | Invalid body returns generic 422. STOP suppresses replies and syncs opt-out. A delayed lookup loses to STOP. Customer-wide suppression, encryption and local model tested | Partial |
| G1 evaluation and economics | tools/replay.py, relay/metrics.py, test_evidence | Replay 300 cases, measure observed outcomes and report incremental rupees per confirmed delivered recovery | [340 development cases and synthetic costs checked](day4.md). Actual cost pending |
| G2 brand settings | relay/brands.py, test_brand_controls_and_stop | Edit Brand settings then test a restricted change and STOP | Local pass |
| Required evaluator | relay/api.py, test_booking | Start twice, compare IDs and inspect JSON. Local API with live sandbox checked for booking | Hosted check pending |
| Engineering (15) | checks workflow, Dockerfile, Alembic | Run README checks on PostgreSQL and inspect readiness | Local delivery engine |
| Bonus serviceability | TMS.serves, test_pins | Reject an unserved PIN then submit a served correction. Preserve the other fields | Live verified |
| Bonus native scripts | language.py, test_languages | Request slots in Hindi and Tamil and check native script | Local pass, public check pending |
| Bonus voice | No implementation | Requires approved recipient and provider | Deferred |

## Release checks

- Day 2 covers all five reasons, structured consent, slot, landmark, PIN, prepaid, refusal, abuse, one reminder, suppression, local interpretation and retry safety.
- Day 3 connects live filters, takeover, full shipment history, contacted and resolved counts, rescued percentage and resolution time to the same service.
- Day 4 checks four languages, ambiguous writes, private-data canaries and recovery costs on fixtures. Both replay sets informed tuning. Independent accuracy remains unknown.
- Day 5 checks a clean install, public repository created after unlock, HTTPS, documentation and both exact POST routes from the README with evaluator mode enabled. Verify courier state after each response, including a lost acknowledgement.
- Up to 30 bonus points depend on working live features. No individual point split is assumed. Prioritise PIN checks and native script. Voice requires explicit permission for a compliant no-reply recipient.
- Walkthrough rehearsal covers ownership of a wrong date, scope decisions and a controlled first week with safety stop conditions.

Booking evidence establishes a courier instruction only. Delivery, RTO improvement and savings remain unmeasured.
