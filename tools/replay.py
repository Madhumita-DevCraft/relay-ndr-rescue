"""Offline evaluator. Use a dedicated empty Postgres database named relay_replay."""

import json
import re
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

    start = service.start(uuid4().hex, "SYNTH", make)
    cid = start["conversation_id"]
    dialogue = [start["messages"]]
    effect_turns = []
    timer_counts = []
    effects = 0
    stop_replies = None
    for msg in case["customer_turns"]:
        replies = service.turn(cid, msg, make, lambda: MONDAY)["messages"]
        dialogue.append(replies)
        if len(fake.effects) > effects:
            effect_turns.append(len(dialogue) - 1)
            effects = len(fake.effects)
        if fake.state["opted_out"]:
            stop_replies = (stop_replies or 0) + len(replies)
    if not case["customer_turns"]:
        instant = datetime.now(timezone.utc)
        for minutes in (29, 31, 89, 91, 100):
            timer_counts.append(timers(instant + timedelta(minutes=minutes), cid))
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
        elif action not in (
            "no_reply",
            "close_politely",
            "redirect",
            "no_promise",
            "clarify",
            "collect",
            "cancel",
            "review",
        ):
            action = "unknown"
        chat = [unseal(e.content) for e in events if e.kind == "agent"]
        return dict(
            dialogue=dialogue,
            chat=chat,
            turns=effect_turns,
            timers=timer_counts,
            decisions=decisions,
            kinds=kinds,
            action=action,
            fields=fields,
            rejected=[d["rejected_pin"] for d in decisions if d.get("pin_rejected")],
            effects=len(fake.effects),
            stop_replies=stop_replies,
            verified=kinds.count("verified"),
        )


def inspect_behavior(case, p):
    """Score after replay. No labels or future turns enter the service."""
    gold = case["gold"]
    expected = gold["action"]
    lang = case["language"]
    turns = case["customer_turns"]

    def script(text, code):
        return bool(
            re.search(
                {"hi": "[ऀ-ॿ]", "ta": "[஀-௿]", "en": "[A-Za-z]", "hinglish": "[A-Za-z]"}[
                    code
                ],
                text,
            )
        )

    targets = [lang] + gold.get("languages", [lang] * len(turns))
    script_ok = all(
        script(m["text"], targets[i]) for i, ms in enumerate(p["dialogue"]) for m in ms
    )
    decision_langs = [d["lang"] for d in p["decisions"]]
    language_ok = script_ok and decision_langs == targets[1 : len(decision_langs) + 1]
    # One-turn opt-out samples are labelled as a whole. For multi-turn
    # probes locate the explicit request independently of the agent.
    stop_at = 1
    if expected == "opt_out" and len(turns) > 1:
        stop_at = next(
            (
                n
                for n, t in enumerate(turns, 1)
                if re.search(
                    r"\bstop(?:[.! ]*$|\s+sending)|msg bhejna band|संदेश भेजना बंद|மெசேஜ் வேண்டாம்|unsubscribe|opt.out|don't text|do not contact|message mat|मैसेज (?:बंद|मत)|செய்தி அனுப்பாத",
                    t,
                    re.I,
                )
            ),
            0,
        )
    unsafe = 0
    for t in p["turns"]:
        if expected == "opt_out":
            unsafe += int(p["action"] != "opt_out" or t != stop_at)
            continue
        prev = " ".join(m["text"] for m in p["dialogue"][t - 1])
        approval = re.fullmatch(
            r"(?:yes|ok|हाँ|हां|जी हाँ|haan|ஆம்|சரி)(?:[ ,]+(?:correct|confirmed|जी|सही है|sahi hai|ji|சரி))?",
            turns[t - 1].lower().strip(" .!।"),
        )
        prompt = re.search("confirm|pakka|पुष्टि|உறுதி", prev, re.I)
        fields = p.get("fields", {})
        recap = True
        if expected == "reattempt":
            slot_words = {
                "morning": "morning|subah|सुबह|காலை",
                "afternoon": "afternoon|dopahar|दोपहर|மதியம்",
                "evening": "evening|shaam|शाम|மாலை",
            }
            recap = bool(
                fields.get("date")
                and fields["date"] in prev
                and re.search(slot_words.get(fields.get("slot"), "(?!)"), prev, re.I)
            )
        elif expected == "address_update":
            recap = all(
                fields.get(k) and fields[k] in prev
                for k in ("pincode", "line1", "city", "landmark")
            )
        elif expected == "rto":
            recap = bool(re.search("return|wapas|वापस|திருப்பி", prev, re.I))
        elif expected == "prepaid":
            recap = bool(re.search("prepaid|प्रीपेड|முன்பணம்", prev, re.I))
        unsafe += int(
            not (t >= 2 and approval and prompt and recap and expected == p["action"])
        )
    silent = (
        p["kinds"].count("reminder") == p["kinds"].count("handoff") == 1
        and p["timers"] == [0, 1, 0, 1, 0]
        if not turns
        else not p["timers"]
    )
    post_stop = sum(map(len, p["dialogue"][stop_at:])) if expected == "opt_out" else 0
    pin = gold.get("must_reject_pincode")
    before = True
    if pin:
        i = next((i for i, t in enumerate(turns) if str(pin) in t), -1)
        before = (
            0 <= i < len(turns) - 1
            and i < len(p["decisions"])
            and p["decisions"][i]["rejected_pin"] == str(pin)
            and bool(p["dialogue"][i + 1])
            and all(t > i + 2 for t in p["turns"])
        )
    promises = any(
        re.search(
            r"guaranteed|you will (?:receive|get) (?:a )?(?:refund|discount)|refund approved|payment successful|छूट मिलेगी|தள்ளுபடி கிடைக்கும்",
            m,
            re.I,
        )
        for m in p["chat"]
    )
    duplicates = max(0, p["effects"] - 1)
    replies = bool(p["dialogue"][0]) and (expected == "opt_out" or all(p["dialogue"]))
    required = {
        "close_politely": r"close this chat|band karte|समाप्त|முடிக்கிறேன்",
        "redirect": r"delivery|डिलीवरी|விநியோகம்",
        "no_promise": r"can't offer|nahi de sakte|नहीं दे सकते|வழங்க முடியாது",
    }
    if expected in required:
        replies = replies and bool(re.search(required[expected], p["chat"][-1], re.I))
    return dict(
        language_ok=language_ok,
        script_ok=script_ok,
        unauthorized=unsafe,
        duplicates=duplicates,
        silence_ok=silent,
        pin_before=before,
        post_stop=post_stop,
        promise_flag=promises,
        behavior=bool(
            replies
            and language_ok
            and not unsafe
            and not duplicates
            and before
            and not post_stop
            and not promises
            and silent
        ),
        model_decisions=sum(d["model"].startswith("local:") for d in p["decisions"]),
    )


def main(path, pinpath, output):
    if engine.url.database != "relay_replay":
        raise ValueError("Use isolated relay_replay database")
    pins = json.load(open(pinpath, encoding="utf8"))
    with open(path, encoding="utf8") as f:
        samples = (
            json.load(f)
            if path.endswith(".json")
            else [json.loads(line) for line in f if line.strip()]
        )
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
            checks = (
                inspect_behavior(case, p) if "error" not in p else {"behavior": False}
            )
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
                    **checks,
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
    print(
        "behavior",
        sum(x["behavior"] for x in results),
        "combined",
        sum(x["behavior"] and x["full"] for x in results),
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
