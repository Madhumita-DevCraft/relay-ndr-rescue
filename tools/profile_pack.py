"""Aggregate only. Never load this module in the app."""

import json
import sys
from collections import Counter
from pathlib import Path


def rows(name):
    with (Path(sys.argv[1]) / f"{name}.jsonl").open(encoding="utf8") as src:
        return [json.loads(line) for line in src if line.strip()]


events = rows("ndr_events")
samples = rows("sample_conversations")
print(
    "events, unique IDs, missing language",
    len(events),
    len({r["ndr_id"] for r in events}),
    sum(not r["customer"].get("preferred_language") for r in events),
)
print(
    "samples, sequences, PIN corrections",
    len(samples),
    len({tuple(r["customer_turns"]) for r in samples}),
    sum(bool(r["gold"].get("must_reject_pincode")) for r in samples),
)
print(Counter(r["gold"]["action"] for r in samples))
