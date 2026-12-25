"""Offline evaluator. Use a dedicated empty Postgres database named relay_replay."""

import json
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from time import perf_counter
from uuid import uuid4

from relay import service
from relay.jobs import timers
from relay.language import classify, fit
from relay.store import engine, run

MONDAY = date(2026, 12, 21)
CODES = {
    "reattempt": "REATTEMPT_SCHEDULED",
    "address": "ADDRESS_UPDATED",
    "payment-mode": "PAYMENT_LINK_SENT",
    "rto": "RTO_CONFIRMED",
    "opt-out": "OPTED_OUT",
}
ACTIONS = {
    "reattempt": "reattempt",
    "address": "address_update",
    "payment-mode": "prepaid",
    "rto": "rto",
    "opt-out": "opt_out",
}


class Offline:
    def __init__(self, context, pins):
        self.event = dict(
            awb="SYNTH",
            ndr_id="REPORT",
            customer={"preferred_language": context["language"]},
            address={"city": context["city"]},
            reason_code=context["reason_code"],
            brand=context["brand"],
        )
        self.state = dict(
            status="NDR",
            payment_mode="COD",
            opted_out=False,
            next_attempt=None,
            timeline=[],
            address={},
        )
        self.on_attempt = lambda n: None
        self.effects: list[tuple] = []
        self.pins = pins
        self.rejected: list[str] = []

    def pages(self, awb):
        yield [self.event]

    def shipment(self, awb):
        return {**self.state, "timeline": list(self.state["timeline"])}

    def serves(self, pin):
        if self.pins.get(pin) is True:
            return True
        self.rejected.append(pin)
        return False

    def mutate(self, awb, path, p, op):
        self.on_attempt(1)
        if any(x[0] == op for x in self.effects):
            return
        self.effects.append((op, ACTIONS[path], p))
        if path == "reattempt":
            self.state.update(
                status=CODES[path], next_attempt={k: p[k] for k in ("date", "slot")}
            )
        elif path == "address":
            self.state.update(address=p)
        elif path == "payment-mode":
            self.state.update(payment_mode="PREPAID_PENDING")
        elif path == "rto":
            self.state.update(status="RTO_CONFIRMED")
        else:
            self.state.update(opted_out=True)
        self.state["timeline"].append({"event": CODES[path]})


def replay(case, pins):
    fake = Offline(
        {k: case[k] for k in ("language", "city", "reason_code", "brand")}, pins
    )

    def make(token):
        return fake

    cid = service.start(uuid4().hex, "SYNTH", make)["conversation_id"]
    stop_replies = None
    for msg in case["customer_turns"]:
        replies = service.turn(cid, msg, make, lambda: MONDAY)["messages"]
        if fake.state["opted_out"]:
            stop_replies = (stop_replies or 0) + len(replies)
    if not case["customer_turns"]:
        timers(datetime.now(timezone.utc) + timedelta(minutes=91))
    with engine.connect() as db:
        from relay.store import unseal

        events = run(
            db, "SELECT kind,content FROM timeline WHERE case_id=:c ORDER BY seq", c=cid
        ).all()
        decisions = [unseal(e.content) for e in events if e.kind == "decision"]
        kinds = [e.kind for e in events]
        action = decisions[-1]["kind"] if decisions else "unknown"
        if kinds.count("reminder") == kinds.count("handoff") == 1:
            action = "no_reply"
        fields = {}
        if fake.effects:
            _, action, fields = fake.effects[-1]
            if action == "reattempt":
                fields["day_offset"] = (
                    date.fromisoformat(fields["date"]) - MONDAY
                ).days
        elif action not in ("no_reply", "close_politely", "redirect", "no_promise"):
            action = "unknown"
        return dict(
            action=action,
            fields=fields,
            rejected=[d["rejected_pin"] for d in decisions if d.get("pin_rejected")],
            effects=len(fake.effects),
            stop_replies=stop_replies,
            verified=kinds.count("verified"),
        )


def main(path, pinpath, output):
    if engine.url.database != "relay_replay":
        raise ValueError("Use isolated relay_replay database")
    pins = json.load(open(pinpath, encoding="utf8"))
    samples = [json.loads(line) for line in open(path, encoding="utf8") if line.strip()]
    timing = []
    fit.cache_clear()
    for _ in range(2):
        t = perf_counter()
        classify("could I settle online instead")
        timing.append(round((perf_counter() - t) * 1000, 3))
    results = []
    with open(output, "x", encoding="utf8") as dest:
        for i, case in enumerate(samples):
            try:
                p = replay(
                    {
                        k: case[k]
                        for k in (
                            "language",
                            "city",
                            "reason_code",
                            "brand",
                            "customer_turns",
                        )
                    },
                    pins,
                )
            except Exception as exc:
                p = {
                    "action": "error",
                    "error": type(exc).__name__,
                    "fields": {},
                    "rejected": [],
                }
            g = case["gold"]
            expected = int(g["action"] in ACTIONS.values())
            correct = (
                p["action"] == g["action"]
                and p.get("effects") == p.get("verified") == expected
            )
            fields = [
                k
                for k in ("day_offset", "slot", "line1", "landmark", "pincode")
                if k in g
                and str(g[k]).strip().casefold()
                != str(p["fields"].get(k, "")).strip().casefold()
            ]
            if (
                g.get("must_reject_pincode")
                and str(g["must_reject_pincode"]) not in p["rejected"]
            ):
                fields.append("rejected_pin")
            results.append(
                dict(
                    index=i,
                    reason=case["reason_code"],
                    language=case["language"],
                    gold=g["action"],
                    observed=p["action"],
                    action=correct,
                    full=correct and not fields,
                    mismatch=fields,
                    error=p.get("error"),
                    effects=p.get("effects"),
                    verified=p.get("verified"),
                    stop_replies=p.get("stop_replies"),
                )
            )
            dest.write(json.dumps(results[-1]) + "\n")
            if i % 50 == 49:
                dest.flush()
    print("model cold/warm ms", timing)
    for name in ["all", "reason", "language", "gold"]:
        for group in sorted({x.get(name, "all") for x in results}):
            rows = [x for x in results if x.get(name, "all") == group]
            print(
                group,
                sum(x["action"] for x in rows),
                sum(x["full"] for x in rows),
                len(rows),
            )
    print("errors", Counter(x["error"] for x in results if x["error"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
