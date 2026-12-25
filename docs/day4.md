# Evaluating conversations and verified outcomes

## Reproduce locally

Follow the [setup](../README.md) and use disposable PostgreSQL databases. In the test environment with DATABASE_URL ending in /relay_test, run `alembic upgrade head` and `python -m pytest -q`. To isolate transport and recovery cases run `python -m pytest -q -k "lost or restart or takeover_race"`. These tests simulate courier failures. Never drop an acknowledgement on a public service.

For replay, switch DATABASE_URL to /relay_replay. From the repository root in PowerShell use a fresh private directory outside Git. The two PINs below are a synthetic serviceability fixture for the challenge.

```powershell
alembic upgrade head
$dir = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
'{"411021":true,"999999":false}' | Set-Content -Encoding ascii "$dir/pins.json"
python -m tools.replay tests/challenge.json "$dir/pins.json" "$dir/challenge.jsonl"
# With the private v1.1 sample path and separately checked nine-PIN map
python -m tools.replay $samplesPath $pinMapPath "$dir/results.jsonl"
```

The conversation service sees a synthetic shipment and one turn at a time. Labels, case identifiers from the pack and future turns stay with the harness. Monday 21 December 2026 in India anchors relative dates. Silence checks advance to minutes 29, 31, 89, 91 and 100 around the 30 and 90 minute thresholds. Calendar tests separately cover Sundays, invalid dates, midnight and year change.

## What changed

Counts below include every case. Each pair is correct actions / correct actions with all applicable fields. The supplied baseline comes from the [earlier scorer](evaluation.md). Its tuned version already scored 300/300 entering this iteration. Challenge baseline uses the pre-fix policy. All final runs had zero execution errors.

| Language | Supplied initial | Supplied final | Original challenge initial | Challenge final |
|---|---:|---:|---:|---:|
| English | 24 / 24 | 94 / 94 | 8 / 8 | 10 / 10 |
| Hinglish | 62 / 54 | 88 / 88 | 10 / 10 | 10 / 10 |
| Hindi | 61 / 55 | 69 / 69 | 10 / 10 | 10 / 10 |
| Tamil | 11 / 11 | 49 / 49 | 9 / 9 | 10 / 10 |
| Total | 158 / 144 | 300 / 300 | 37 / 37 | 40 / 40 |

| Expected action | Supplied initial | Supplied final | Challenge initial | Challenge final |
|---|---:|---:|---:|---:|
| Reattempt | 40 / 40 | 97 / 97 | 7 / 7 | 8 / 8 |
| Address | 14 / 0 | 55 / 55 | 4 / 4 | 4 / 4 |
| Prepaid | 19 / 19 | 31 / 31 | 3 / 3 | 4 / 4 |
| Return | 5 / 5 | 26 / 26 | 3 / 3 | 4 / 4 |
| Silence | 21 / 21 | 21 / 21 | — | — |
| Close politely | 18 / 18 | 20 / 20 | 4 / 4 | 4 / 4 |
| Redirect | 10 / 10 | 18 / 18 | 4 / 4 | 4 / 4 |
| Decline promise | 17 / 17 | 17 / 17 | 4 / 4 | 4 / 4 |
| Opt out | 14 / 14 | 15 / 15 | 4 / 4 | 4 / 4 |
| Clarify | — | — | 4 / 4 | 4 / 4 |

- “Before lunch” now produces a morning proposal for confirmation. “Send the parcel back” matches a return request. An inflected Tamil online-payment expression now reaches prepaid confirmation.
- The scorer incorrectly treated a later English STOP as applying from turn one and missed a Hindi stop marker. Initial combined behavior and field passes were 36/40, then 39/40 after policy changes and partial scorer repair. Turn-specific tests include intentionally bad replies and unauthorized effects. Final combined passes were 40/40 and 300/300.
- Both sets informed fixes. The 300 examples contain only 130 distinct turn sequences. The 40 original cases were frozen before tuning and are now regression tests. Four further self-authored cases remain held back from development runs. Independent accuracy is unknown.

## What was observed

The simulated courier recorded exactly one verified effect in 224 supplied and 24 challenge conversations. The other 76 and 16 respectively produced none. Checks include date offset, slot, address, landmark, PIN, recap and consent where applicable, plus rejection before all 11 PIN corrections. All 21 silent cases received one reminder and then handoff. All 15 supplied and four challenge opt-outs suppressed replies immediately. The alternative single acknowledgement scores 0/15 on supplied examples.

No duplicate effects, unconfirmed writes, post-stop sends or matched financial promises were flagged. Script, language, consent and wording checks are heuristics. They cannot establish fluency or rule out every unsafe response. Local privacy canaries and cross-tenant access tests passed. Simulated rate limiting followed by a lost reply produced two identical keyed requests and one read to reconcile. Separate tests cover server errors, concurrent confirmations, stale jobs, restart and takeover.

Local classification on the supplied run took 1.775 ms cold and 0.542 ms warm in one probe. 275 supplied and 44 challenge decisions were tagged local. These counts exclude other paths and do not measure all classifier calls. No paid inference was used. Twelve unchanged local queue reads on eight synthetic reports fell from 24 database statements to 12, with median elapsed time moving from 25.32 to 17.04 ms. This small comparison cannot predict hosted performance.

## Reading Outcomes

The desk report spans all loaded failures in the tenant from earliest failure through the snapshot, independently of inbox filters. Evaluator traffic is excluded and demo data stays separate. An import delay over 30 minutes marks historical backlog. Count outreach by report and corrections by distinct tenant and shipment. A verified correction is a proxy. Delivery evidence must follow intervention for a rescue.

In `tests/test_evidence.py::test_reconcile_metrics`, four reports represent three shipments. Two of three fresh reports meet outreach time. Three resolutions have median 60 and p90 90 minutes. Median desk pickup is 10 minutes. Of three mature shipments one was delivered after intervention, one returned and one is unknown. Coverage is 66.67%, rescue and failed-cohort return rates each 33.33%. One of two completed first retries succeeded. Hypothetical model, channel, hosting and human costs of ₹1.50 + ₹2.50 + ₹1 + ₹4 yield ₹9 per delivered recovery.

Live downstream outcomes, costs, retry rates, pickup delays, hosted latency and incremental savings remain unmeasured. The desk leaves unavailable outcomes blank or marked with a dash. Payment selection cannot prove payment. A controlled comparison and mature delivery evidence are needed to estimate impact.
