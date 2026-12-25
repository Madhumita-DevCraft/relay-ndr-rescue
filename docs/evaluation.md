# Day 2 | What has been verified

The supplied development set contains 300 conversations but only 130 distinct turn sequences. The first replay preceded tuning. We then inspected aggregate failure patterns and adjusted confirmation vocabulary, ambiguity checks, address boundaries and landmark handling. These are in-sample results. Hidden conversations, linguistic quality and real delivery rates remain unmeasured.

| Language | Cases | Initial action | Initial action and fields | Revised action and fields |
|---|---:|---:|---:|---:|
| English | 94 | 24 | 24 | 94 |
| Hinglish | 88 | 62 | 54 | 88 |
| Hindi | 69 | 61 | 55 | 69 |
| Tamil | 49 | 11 | 11 | 49 |
| Total | 300 | 158 | 144 | 300 |

The initial action score was 52.7% and the combined score was 48%. The revised run matched 300 actions and all fields checked below. Both runs included all cases, with zero execution errors.

## How to interpret the result

Use the README command with a private v1.1 pack and separate PostgreSQL database. For the baseline see commit 78e7241. Replay uses the production service, a simulated courier and Monday 21 December 2026 in India for relative dates. A simulated clock advances silence past both timers. Nine distinct six-digit candidates were checked separately with the live PIN API. No gold values, sequence IDs or future messages enter the agent.

The revised scorer requires the expected number of simulated effects and verified operations. It compares day offset, slot, address line, landmark, PIN and required invalid-PIN rejection when applicable. It uses the logged decision for non-writing responses and timeline events for silence. It does not grade every sentence or prove consent independently. Separate tests cover these boundaries.

- 97 schedules, 55 addresses including 11 PIN corrections, 31 prepaid selections, 26 returns and 15 opt-outs produced 224 single verified effects. No case produced multiple effects.
- 21 silent customers, 20 polite closures, 18 redirects and 17 refusals to promise benefits produced zero writes.
- Immediate silence after STOP matched the client constraint in 15/15 opt-out cases. It meets the sample's alternative one-acknowledgement expectation in 0/15. The action score is reported separately.
- Local character n-gram classification took 2.55 ms cold and 0.52 ms warm in a single container observation. This measures classification only. No paid model or external inference call is used.

## Live sandbox

Through local evaluator routes, five fresh reports each showed an unchanged shipment before consent or STOP and one new courier event afterward. A rejected PIN was corrected without losing the other address fields. The prepaid write first went to review because the sandbox reports a pending payment and a sent link. A subsequent read verified the same saved operation without resending it. Payment completion remains unknown. STOP returned no text and suppressed a later confirmation.

A separate earlier same-key replay left the schedule unchanged. Timeouts, restart and concurrent confirmations were tested with simulated transport. Public deployment is pending. Cost per delivered recovery cannot be computed from these bookings.
