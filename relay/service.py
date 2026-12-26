"""Synchronous service. One API worker, with per-shipment serialization."""

import re
import threading
from contextlib import nullcontext
from datetime import date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from .actions import allowed, write
from .actions import verified as verified
from .brands import settings, style
from .language import say
from .policy import REASONS, Decision, clean, consent, decide, opening, stop, success
from .policy import eligible as eligible
from .store import engine, fingerprint, ingest, register, run, seal, unseal
from .timing import schedule
from .tms import TMS, Rejected, Uncertain

IST = ZoneInfo("Asia/Kolkata")
locks = [threading.Lock() for _ in range(257)]


def today() -> date:
    return datetime.now(IST).date()


def parse(message: str, now: date):
    d = decide(
        message, "en", "CUSTOMER_NOT_REACHABLE", "", {}, False, now, lambda pin: False
    )
    if d.offer and d.draft["action"] == "reattempt":
        return d.draft["payload"]
    return None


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


def customer(e: dict) -> str:
    phone = re.sub(r"\D", "", e.get("customer", {}).get("phone") or "")
    return fingerprint(phone[-10:] if len(phone) >= 10 else "awb:" + e["awb"])


def suppressed(db, tenant, key):
    return bool(
        run(
            db,
            "SELECT 1 FROM suppressions WHERE tenant=:t AND customer=:k",
            t=tenant,
            k=key,
        ).first()
    )


def silence(db, tenant, key):
    run(
        db,
        "INSERT INTO suppressions(tenant,customer) VALUES(:t,:k) ON CONFLICT DO NOTHING",
        t=tenant,
        k=key,
    )
    affected = run(
        db,
        "UPDATE cases SET state='silent' WHERE tenant=:t AND customer=:k AND state!='silent' RETURNING id",
        t=tenant,
        k=key,
    ).all()
    for row in affected:
        audit(db, row.id, "contact_stopped")
    run(
        db,
        "UPDATE jobs SET state='cancelled' WHERE state='pending' AND case_id IN (SELECT id FROM cases WHERE tenant=:t AND customer=:k)",
        t=tenant,
        k=key,
    )


def start(token: str, awb: str, make=TMS, channel="eval"):
    tms = make(token)
    with lock_for(fingerprint(token), fingerprint(awb)):
        events = [e for page in tms.pages(awb) for e in page]
        if not events:
            raise Rejected()
        s = tms.shipment(awb)
        tenant = register(token)
        ids = ingest(tenant, events)
        event = events[0]
        key = customer(event)
        cid = ids[fingerprint(event["ndr_id"])]
        with engine.begin() as db:
            case = run(
                db, "UPDATE cases SET customer=:k WHERE id=:c RETURNING *", c=cid, k=key
            ).one()
            if case.state != "new" and case.channel != channel:
                raise Rejected()
            run(db, "UPDATE cases SET channel=:ch WHERE id=:c", ch=channel, c=cid)
            snapshot(db, case, s)
            greeting = None
            if s.get("opted_out") is True or suppressed(db, tenant, key):
                silence(db, tenant, key)
            elif case.state == "new":
                lang, greeting = opening(event)
                state = "open"
                if channel != "eval":
                    brand = settings(db, tenant, event["brand"])
                    greeting = style(lang, greeting, brand)
                    if lang not in brand.languages:
                        greeting = say(lang, "review")
                        state = "review"
                if (
                    len(ids) != 1
                    or s.get("status") != "NDR"
                    or s.get("opted_out") is not False
                    or s.get("next_attempt")
                    or event["reason_code"] not in REASONS
                ):
                    state = "review"
                    greeting = None
                run(
                    db,
                    "UPDATE cases SET state=:s,lang=:l WHERE id=:c",
                    s=state,
                    l=lang,
                    c=cid,
                )
                audit(db, cid, "opened" if greeting else "requires_review", s)
                if greeting and state == "open":
                    for kind, minutes in schedule():
                        run(
                            db,
                            "INSERT INTO jobs(case_id,kind,revision,due) VALUES(:c,:k,0,now()+:m * interval '1 minute')",
                            c=cid,
                            k=kind,
                            m=minutes,
                        )
            return {"conversation_id": cid, **response(db, cid, greeting)}


def finish(cid, op, action, payload, outcome, after):
    with engine.begin() as db:
        case = run(db, "SELECT * FROM cases WHERE id=:c FOR UPDATE", c=cid).one()
        if after:
            snapshot(db, case, after)
        if action == "opt_out" and outcome == "rejected":
            outcome = "uncertain"
        run(
            db,
            "UPDATE operations SET state=:s,finished=now(),lease=now()+interval '1 minute' WHERE id=:o",
            s=outcome,
            o=str(op),
        )
        audit(db, cid, outcome, after)
        if after and after.get("opted_out"):
            silence(db, case.tenant, case.customer)
        if (
            action == "opt_out"
            or case.state == "silent"
            or suppressed(db, case.tenant, case.customer)
        ):
            return response(db, cid)
        state = {"verified": "done", "rejected": "review", "uncertain": "uncertain"}[
            outcome
        ]
        run(db, "UPDATE cases SET state=:s WHERE id=:c", s=state, c=cid)
        if case.owner != "bot":
            return response(db, cid)
        return response(
            db,
            cid,
            success(case.lang, action, payload)
            if state == "done"
            else say(case.lang, "review"),
        )


def dispatch(tms, awb, cid, op, action, payload, before):
    def record(number):
        with engine.begin() as db:
            case = run(db, "SELECT * FROM cases WHERE id=:c FOR UPDATE", c=cid).one()
            if action != "opt_out" and (
                case.owner != "bot"
                or case.state not in ("pending", "uncertain")
                or suppressed(db, case.tenant, case.customer)
            ):
                raise Uncertain()
            count = run(
                db,
                "UPDATE operations SET attempts=attempts+1 WHERE id=:o RETURNING attempts",
                o=str(op),
            ).scalar_one()
            audit(db, cid, "attempt", {"operation": str(op), "number": count})

    tms.on_attempt = record
    outcome, after = write(tms, awb, action, payload, op, before)
    return finish(cid, op, action, payload, outcome, after)


def save_operation(db, case, seq, action, payload, before):
    op = uuid4()
    run(
        db,
        """INSERT INTO operations(id,case_id,revision,action,consent,prior,payload,lease)
     VALUES(:o,:c,:r,:a,:y,:b,:p,now()+interval '3 minutes')""",
        o=str(op),
        c=case.id,
        r=case.revision,
        a=action,
        y=seq,
        b=seal(before),
        p=seal(payload),
    )
    if action != "opt_out":
        run(db, "UPDATE cases SET state='pending' WHERE id=:c", c=case.id)
    audit(db, case.id, "dispatch", str(op))
    return op


def turn(
    cid: str,
    message: str,
    make=TMS,
    clock=today,
    channel="eval",
    expected_revision=None,
):
    with engine.connect() as db:
        row = run(db, "SELECT tenant,awb FROM cases WHERE id=:c", c=cid).first()
        if not row:
            raise Rejected()
    # STOP must persist while a slow lookup or a rate-limited send holds the shipment lock.
    with nullcontext() if stop(message) else lock_for(*row):
        with engine.begin() as db:
            case = run(
                db,
                """SELECT c.*,t.credential,s.snapshot FROM cases c JOIN tenants t ON t.id=c.tenant
              JOIN shipments s ON s.tenant=c.tenant AND s.awb=c.awb
              WHERE c.id=:c AND (expires>now() OR c.state IN ('pending','uncertain')) FOR UPDATE OF c""",
                c=cid,
            ).first()
            if not case or case.state == "new" or case.channel != channel:
                raise Rejected()
            if (
                expected_revision is not None
                and case.revision != expected_revision
                and consent(clean(message))
            ):
                raise Rejected()
            event = unseal(case.source)
            awb = event["awb"]
            key = case.customer or customer(event)
            if not case.customer:
                run(db, "UPDATE cases SET customer=:k WHERE id=:c", k=key, c=cid)
            seq = audit(db, cid, "customer", message)
            run(
                db,
                "UPDATE jobs SET state='cancelled' WHERE case_id=:c AND state='pending'",
                c=cid,
            )
            if suppressed(db, case.tenant, key) or case.state == "silent":
                return response(db, cid)
            tms = make(unseal(case.credential))
            if stop(message):
                silence(db, case.tenant, key)
                before = unseal(case.snapshot) if case.snapshot else {}
                op = save_operation(db, case, seq, "opt_out", {}, before)
                audit(db, cid, "local_suppression")
            else:
                if case.owner != "bot" or case.state in ("done", "review", "closed"):
                    return response(db, cid)
                if case.state in ("pending", "uncertain"):
                    return response(db, cid, say(case.lang, "review"))
                op = None
        if op:
            try:
                fresh = tms.shipment(awb)
                if fresh.get("opted_out"):
                    return finish(cid, op, "opt_out", {}, "verified", fresh)
                before = fresh
                with engine.begin() as db:
                    run(
                        db,
                        "UPDATE operations SET prior=:b WHERE id=:o",
                        b=seal(fresh),
                        o=str(op),
                    )
            except (Rejected, Uncertain):
                pass
            return dispatch(tms, awb, cid, op, "opt_out", {}, before)
        old = unseal(case.proposal) if case.proposal else {}
        try:
            d = decide(
                message,
                case.lang,
                event["reason_code"],
                event.get("address", {}).get("city", ""),
                old or {},
                case.state == "offered",
                clock(),
                tms.serves,
                case.revision,
            )
            if d.dispatch:
                payload = d.draft["payload"]
                before = tms.shipment(awb)
                valid = allowed(d.kind, before, payload, clock(), tms)
        except (Rejected, Uncertain):
            d = Decision("review", case.lang, say(case.lang, "review"))
        with engine.begin() as db:
            current = run(db, "SELECT * FROM cases WHERE id=:c FOR UPDATE", c=cid).one()
            if (
                current.revision != case.revision
                or current.owner != "bot"
                or current.state != case.state
                or suppressed(db, case.tenant, key)
            ):
                return response(db, cid)
            if channel != "eval":
                brand = settings(db, case.tenant, event["brand"])
                if d.lang not in brand.languages or (
                    d.draft.get("action") and d.draft["action"] not in brand.actions
                ):
                    d = Decision("review", d.lang, say(d.lang, "review"))
            audit(
                db,
                cid,
                "decision",
                {
                    "kind": d.kind,
                    "lang": d.lang,
                    "model": d.model,
                    "pin_rejected": bool(d.rejected_pin),
                    "rejected_pin": d.rejected_pin,
                },
            )
            if not d.dispatch:
                state = {"review": "review", "close_politely": "closed"}.get(
                    d.kind, "offered" if d.offer else "open"
                )
                run(
                    db,
                    "UPDATE cases SET proposal=:p,revision=revision+1,state=:s,lang=:l WHERE id=:c",
                    p=seal(d.draft),
                    s=state,
                    l=d.lang,
                    c=cid,
                )
                if d.offer:
                    audit(db, cid, "proposal", d.draft)
                return response(db, cid, d.reply)
            snapshot(db, case, before)
            if before.get("opted_out"):
                silence(db, case.tenant, key)
                return response(db, cid)
            conflict = run(
                db,
                """SELECT 1 FROM operations o JOIN cases c ON c.id=o.case_id
                 WHERE c.tenant=:t AND c.awb=:a AND o.state IN ('pending','uncertain')""",
                t=case.tenant,
                a=case.awb,
            ).first()
            if conflict or not valid:
                run(db, "UPDATE cases SET state='review' WHERE id=:c", c=cid)
                audit(db, cid, "precondition_failed")
                return response(db, cid, say(case.lang, "review"))
            op = save_operation(db, case, seq, d.kind, payload, before)
        return dispatch(tms, awb, cid, op, d.kind, payload, before)
