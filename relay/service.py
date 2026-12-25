"""Synchronous service. One API worker, with per-shipment serialization."""

import re
import threading
from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from .store import engine, fingerprint, ingest, register, run, seal, unseal
from .tms import TMS, Rejected, Uncertain

IST = ZoneInfo("Asia/Kolkata")
locks = [threading.Lock() for _ in range(257)]
REVIEW = "I can't verify a booking. Please wait for review."
ASK = "We couldn't reach you for delivery. Send YYYY-MM-DD and morning, afternoon or evening."


def today() -> date:
    return datetime.now(IST).date()


def eligible(day: date, now: date) -> bool:
    return 0 <= (day - now).days <= 3 and day.weekday() != 6


def parse(message: str, now: date):
    match = re.fullmatch(
        r"(?:please deliver (?:on )?)?(\d{4}-\d\d-\d\d|tomorrow|today) (?:in the )?(morning|afternoon|evening)[.!]?",
        message,
    )
    if not match:
        return None
    when, slot = match.groups()
    try:
        day = (
            now + timedelta(days=int(when == "tomorrow"))
            if when in ("today", "tomorrow")
            else date.fromisoformat(when)
        )
    except ValueError:
        return None
    if eligible(day, now):
        return dict(date=str(day), slot=slot, note="Confirmed by customer")


def audit(db, cid, kind, content=None):
    return run(
        db,
        "INSERT INTO timeline(case_id,kind,content) VALUES(:c,:k,:v) RETURNING seq",
        c=cid,
        k=kind,
        v=seal(content),
    ).scalar_one()


def response(db, cid, message=None):
    if message:
        audit(db, cid, "agent", message)
    return {"messages": [{"text": message}] if message else []}


def snapshot(db, case, s):
    run(
        db,
        "UPDATE shipments SET snapshot=:s WHERE tenant=:t AND awb=:a",
        s=seal(s),
        t=case.tenant,
        a=case.awb,
    )


def lock_for(tenant, awb):
    return locks[hash((tenant, awb)) % len(locks)]


def available(s):
    return (
        s.get("status") == "NDR"
        and s.get("opted_out") is False
        and "next_attempt" in s
        and s["next_attempt"] is None
    )


def start(token: str, awb: str, make=TMS):
    tms = make(token)
    with lock_for(fingerprint(token), fingerprint(awb)):
        events = [e for page in tms.pages(awb) for e in page]
        if not events:
            raise Rejected()
        s = tms.shipment(awb)
        tenant = register(token)
        ids = ingest(tenant, events)
        cid = next(iter(ids.values()))
        with engine.begin() as db:
            case = run(db, "SELECT * FROM cases WHERE id=:c FOR UPDATE", c=cid).one()
            snapshot(db, case, s)
            if case.state == "new":
                if s.get("opted_out") is not False:
                    state = "silent"
                elif (
                    len(ids) != 1
                    or not available(s)
                    or events[0]["reason_code"] != "CUSTOMER_NOT_REACHABLE"
                ):
                    state = "review"
                else:
                    state = "open"
                run(db, "UPDATE cases SET state=:s WHERE id=:c", s=state, c=cid)
                result = response(db, cid, ASK if state == "open" else None)
            else:
                result = response(db, cid)
            return {"conversation_id": cid, **result}


def turn(cid: str, message: str, make=TMS, clock=today):
    with engine.connect() as db:
        row = run(db, "SELECT tenant,awb FROM cases WHERE id=:c", c=cid).first()
        if not row:
            raise Rejected()
    with lock_for(*row):
        with engine.begin() as db:
            case = run(
                db,
                """SELECT c.*,t.credential FROM cases c JOIN tenants t ON t.id=c.tenant
              WHERE c.id=:c AND (expires>now() OR c.state IN ('pending','uncertain')) FOR UPDATE OF c""",
                c=cid,
            ).first()
            if not case:
                raise Rejected()
            seq = audit(db, cid, "customer", message)
            line = " ".join(message.lower().split())
            if line.strip(".! ") in ("stop", "unsubscribe", "please stop messaging me"):
                run(
                    db,
                    "UPDATE cases SET state='silent' WHERE tenant=:t AND awb=:a",
                    t=case.tenant,
                    a=case.awb,
                )
                audit(db, cid, "local_suppression")
                return response(db, cid)
            if case.state in ("silent", "done", "review"):
                return response(db, cid)
            if case.state in ("pending", "uncertain"):
                return response(db, cid, REVIEW)
            if case.state != "offered" or line.rstrip(".!") not in (
                "yes",
                "confirm",
                "yes, confirmed",
                "yes confirmed",
            ):
                draft = parse(line, clock())
                run(
                    db,
                    "UPDATE cases SET proposal=:p, revision=revision+1,state=:s WHERE id=:c",
                    p=seal(draft),
                    s="offered" if draft else "open",
                    c=cid,
                )
                if not draft:
                    return response(
                        db,
                        cid,
                        "Please give a date from today through three days ahead, excluding Sunday, and a slot (morning, afternoon or evening).",
                    )
                day = date.fromisoformat(draft["date"])
                return response(
                    db,
                    cid,
                    f"Re-attempt on {day:%A} {day}, {draft['slot']} IST. Reply yes to confirm.",
                )
            payload = unseal(case.proposal)
            awb = unseal(case.source)["awb"]
            tms = make(unseal(case.credential))
        before = tms.shipment(awb)
        op = uuid4()
        with engine.begin() as db:
            snapshot(db, case, before)
            run(
                db,
                "SELECT 1 FROM shipments WHERE tenant=:t AND awb=:a FOR UPDATE",
                t=case.tenant,
                a=case.awb,
            )
            conflict = run(
                db,
                """SELECT 1 FROM cases WHERE tenant=:t AND awb=:a
             AND (state IN ('pending','uncertain','silent') OR (id=:c AND (revision<>:r OR state<>'offered')))""",
                t=case.tenant,
                a=case.awb,
                c=cid,
                r=case.revision,
            ).first()
            if (
                conflict
                or not available(before)
                or not eligible(date.fromisoformat(payload["date"]), clock())
            ):
                run(
                    db,
                    "UPDATE cases SET state='review' WHERE id=:c AND state='offered'",
                    c=cid,
                )
                return response(
                    db, cid, None if conflict or before.get("opted_out") else REVIEW
                )
            run(
                db,
                """INSERT INTO operations(id,case_id,revision,action,consent,prior,payload)
             VALUES(:o,:c,:r,'reattempt',:y,:b,:p)""",
                o=str(op),
                c=cid,
                r=case.revision,
                y=seq,
                b=seal(before),
                p=case.proposal,
            )
            run(db, "UPDATE cases SET state='pending' WHERE id=:c", c=cid)
            audit(db, cid, "dispatch", str(op))

        def record_attempt(number: int):
            with engine.begin() as db:
                audit(db, cid, "attempt", {"operation": str(op), "number": number})

        tms.on_attempt = record_attempt
        outcome = "uncertain"
        after = None
        try:
            tms.book(awb, payload, op)
        except Rejected:
            outcome = "rejected"
        except Uncertain:
            pass
        if outcome != "rejected":
            try:
                after = tms.shipment(awb)
                if verified(before, after, payload):
                    outcome = "verified"
            except (Rejected, Uncertain):
                pass
        with engine.begin() as db:
            if after:
                snapshot(db, case, after)
            run(db, "UPDATE operations SET state=:s WHERE id=:o", s=outcome, o=str(op))
            state = {
                "verified": "done",
                "rejected": "review",
                "uncertain": "uncertain",
            }[outcome]
            run(db, "UPDATE cases SET state=:s WHERE id=:c", s=state, c=cid)
            audit(db, cid, outcome, after)
            if after and after.get("opted_out"):
                return response(db, cid)
            return response(
                db,
                cid,
                f"Booked for {payload['date']}, {payload['slot']} IST."
                if state == "done"
                else REVIEW,
            )


def verified(before: dict, after: dict, payload: dict) -> bool:
    old, new = before["timeline"], after["timeline"]
    return (
        available(before)
        and after.get("status") == "REATTEMPT_SCHEDULED"
        and after.get("next_attempt") == {k: payload[k] for k in ("date", "slot")}
        and len(new) == len(old) + 1
        and new[:-1] == old
        and new[-1].get("event") == "REATTEMPT_SCHEDULED"
    )
