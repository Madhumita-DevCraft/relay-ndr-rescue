"""Capability sessions isolate the desk, each recipient and evaluator traffic."""

import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from . import service
from .brands import Brand
from .demo import SEEDS, Demo, courier, seed
from .metrics import Report, measure
from .store import engine, fingerprint, register, run, unseal
from .tms import Rejected

router = APIRouter(prefix="/api/web")


class Text(BaseModel):
    revision: int | None = None
    text: str = Field(min_length=1, max_length=2000)


class Login(BaseModel):
    password: str = ""


class Change(BaseModel):
    action: str
    text: str = ""


def issue(db, tenant, operator=None, case=None):
    token = secrets.token_urlsafe(32)
    run(
        db,
        "INSERT INTO sessions VALUES(:k,:t,:o,:c,now()+interval '12 hours')",
        k=fingerprint(token),
        t=tenant,
        o=operator,
        c=case,
    )
    return token


def auth(authorization: str = Header("")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401)
    with engine.connect() as db:
        actor = run(
            db,
            """SELECT s.tenant,s.operator,s.case_id,o.role FROM sessions s
          LEFT JOIN operators o ON o.id=s.operator WHERE s.token=:k AND s.expires>now()""",
            k=fingerprint(authorization[7:]),
        ).first()
    if not actor:
        raise HTTPException(401)
    return actor


def desk(actor=Depends(auth)):
    if not actor.operator:
        raise HTTPException(403)
    return actor


def scoped(db, actor, ref, lock=False):
    case = run(
        db,
        """SELECT * FROM cases WHERE tenant=:t AND ref=:r AND channel <> 'eval'"""
        + (" FOR UPDATE" if lock else ""),
        t=actor.tenant,
        r=str(ref),
    ).first()
    if not case or (not actor.operator and actor.case_id != case.id):
        raise Rejected()
    return case


@router.post("/sessions")
def login(body: Login):
    if body.password:
        expected = os.getenv("OPS_SECRET", "")
        key = os.getenv("OPS_TMS_KEY", "")
        if (
            not key
            or len(expected) < 24
            or not hmac.compare_digest(expected.encode(), body.password.encode())
        ):
            raise HTTPException(401)
        tenant = register(key)
        role = "operator"
    else:
        if os.getenv("ENABLE_DEMO", "true") != "true":
            raise HTTPException(401)
        key = "demo:" + secrets.token_urlsafe(32)
        tenant = register(key)
        role = "demo"
        seed(tenant)
        for i in range(len(SEEDS)):
            awb = f"DLV{842061 + i * 137}"
            cid = service.start(key, awb, Demo, "demo")["conversation_id"]
            if i == 0:
                service.turn(
                    cid, "I missed the call. Can you come back?", Demo, channel="demo"
                )
            if i == 1:
                service.turn(cid, "Mera address badalna hai", Demo, channel="demo")
            if i in (1, 3):
                with engine.begin() as db:
                    run(db, "UPDATE cases SET owner='desk' WHERE id=:c", c=cid)
                    service.audit(db, cid, "handoff")
            if i == 6:
                service.turn(cid, "switch to prepaid", Demo, channel="demo")
                service.turn(cid, "yes", Demo, channel="demo")
    with engine.begin() as db:
        op = run(
            db,
            "INSERT INTO operators(tenant,role) VALUES(:t,:r) ON CONFLICT(tenant,role) DO UPDATE SET role=:r RETURNING id",
            t=tenant,
            r=role,
        ).scalar_one()
        return {"token": issue(db, tenant, operator=op)}


def brief(case):
    e = unseal(case.source)
    return dict(
        ref=str(case.ref),
        awb=e["awb"],
        name=e["customer"].get("name", "Customer")
        if case.channel == "demo"
        else "Customer " + e["awb"][-4:],
        brand=e["brand"],
        city=e.get("address", {}).get("city", ""),
        lang=case.lang,
        reason=e["reason_code"],
        state=case.state,
        owner=case.owner,
        payment=e.get("payment_mode"),
        attempt=e.get("attempt_no", 1),
        failed=e.get("attempted_at") or case.created.isoformat(),
    )


def reports(db, tenant):
    return run(
        db,
        """WITH events AS (
       SELECT l.case_id,min(at) FILTER(WHERE kind='agent') contact,
        min(at) FILTER(WHERE kind='customer') reply,
        min(at) FILTER(WHERE kind='handoff') handed,
        min(at) FILTER(WHERE kind='take') taken,
        bool_or(kind='reminder') reminded
       FROM timeline l JOIN cases c ON c.id=l.case_id WHERE c.tenant=:t GROUP BY l.case_id
    ), changes AS (
       SELECT o.case_id,min(o.finished) FILTER(WHERE o.action='rto') terminal,
       min(o.finished) FILTER(WHERE o.action IN ('address_update','reattempt','prepaid')) correction
       FROM operations o JOIN cases c ON o.case_id=c.id WHERE c.tenant=:t AND o.state='verified' GROUP BY o.case_id
    )
    SELECT c.*,e.contact,e.reply,e.handed,e.taken,e.reminded,v.terminal,v.correction
    FROM cases c LEFT JOIN events e ON e.case_id=c.id LEFT JOIN changes v ON v.case_id=c.id
    WHERE c.tenant=:t AND c.channel!='eval' ORDER BY c.created,c.ref""",
        t=tenant,
    ).all()


@router.get("/queue")
def queue(actor=Depends(desk), since: str = ""):
    with engine.connect() as db:
        version = fingerprint(
            str(
                run(
                    db,
                    """SELECT count(*),max(updated),
           (SELECT max(seq) FROM timeline l JOIN cases a ON a.id=l.case_id WHERE a.tenant=:t AND a.channel!='eval')
           FROM cases WHERE tenant=:t AND channel!='eval'""",
                    t=actor.tenant,
                ).one()
            )
        )
        if version == since:
            return {"same": True}
        rows = reports(db, actor.tenant)
        config = {
            r.brand: r.policy
            for r in run(db, "SELECT * FROM brands WHERE tenant=:t", t=actor.tenant)
        }
        return {
            "role": actor.role,
            "version": version,
            "brands": config,
            "rows": [
                dict(
                    **brief(r),
                    contact=r.contact,
                    reply=r.reply,
                    resolved=r.terminal,
                    corrected=bool(r.correction),
                )
                for r in rows
            ],
        }


@router.get("/impact")
def impact(actor=Depends(desk)):
    now = datetime.now(timezone.utc)
    channel = "demo" if actor.role == "demo" else "web"
    data = []
    with engine.connect() as db:
        for r in reports(db, actor.tenant):
            failed = datetime.fromisoformat(brief(r)["failed"])
            if failed.tzinfo is None:
                failed = failed.replace(tzinfo=service.IST)
            data.append(
                Report(
                    tenant=r.tenant,
                    case=r.id,
                    awb=r.awb,
                    failed=failed,
                    channel=channel,
                    contact=r.contact,
                    reply=r.reply,
                    correction=r.correction,
                    returned=r.terminal,
                    opt_out=r.state == "silent",
                    closed=r.state == "closed",
                    reminded=bool(r.reminded),
                    handed=r.handed,
                    taken=r.taken,
                    backlog=r.created - failed > timedelta(minutes=30),
                )
            )
    start = min([r.failed for r in data] + [now - timedelta(seconds=1)])
    return {
        "start": start,
        "end": now,
        **measure(data, {}, start, now, channel=channel),
    }


@router.get("/case/{ref}")
def detail(ref: UUID, actor=Depends(auth), since: int = -1):
    with engine.connect() as db:
        case = scoped(db, actor, ref)
        last = run(
            db, "SELECT coalesce(max(seq),0) FROM timeline WHERE case_id=:c", c=case.id
        ).scalar_one()
        if last == since:
            return {"same": True}
        events = []
        for r in run(
            db, "SELECT * FROM timeline WHERE case_id=:c ORDER BY seq", c=case.id
        ):
            chat = r.kind in ("customer", "agent", "operator")
            if not chat and not actor.operator:
                continue
            body = unseal(r.content) if chat else ""
            if r.kind == "decision":
                body = unseal(r.content)["kind"]
            events.append(dict(id=r.seq, kind=r.kind, text=body, at=r.at))
        ops = []
        if actor.operator:
            for op in run(
                db,
                """SELECT o.*,l.at AS confirmed FROM operations o JOIN cases a ON o.case_id=a.id
                     JOIN timeline l ON l.seq=o.consent WHERE a.tenant=:tenant AND a.awb=:awb AND a.channel!='eval' ORDER BY consent""",
                tenant=case.tenant,
                awb=case.awb,
            ):
                p = unseal(op.payload)
                change = {
                    "address_update": "Address and PIN",
                    "rto": "Return to sender",
                    "opt_out": "Stop contact",
                    "prepaid": "Prepaid requested",
                    "reattempt": f"{p.get('date', '')} {p.get('slot', '')}",
                }
                ops.append(
                    dict(
                        action=op.action,
                        state=op.state,
                        attempts=op.attempts,
                        revision=op.revision,
                        change=change.get(op.action, op.action),
                        confirmed=op.confirmed,
                        finished=op.finished,
                    )
                )
        data = brief(case)
        data["simulation"] = case.channel == "demo"
        # Customer projection excludes audit records, internal identifiers and addresses.
        if case.state == "done":
            verified = run(
                db,
                """SELECT action,payload,finished FROM operations
                WHERE case_id=:c AND state='verified' AND action!='opt_out'
                ORDER BY consent DESC LIMIT 1""",
                c=case.id,
            ).first()
            if verified:
                payload = unseal(verified.payload)
                data["receipt"] = dict(
                    action=verified.action,
                    finished=verified.finished,
                    date=payload.get("date"),
                    slot=payload.get("slot"),
                )
        if not actor.operator:
            data.pop("name")
        data.update(revision=case.revision, events=events, last=last, operations=ops)
        return data


@router.post("/case/{ref}/link")
def link(ref: UUID, actor=Depends(desk)):
    with engine.begin() as db:
        case = scoped(db, actor, ref)
        if case.state in ("new", "silent"):
            raise HTTPException(409)
        return {"token": issue(db, actor.tenant, case=case.id)}


@router.post("/case/{ref}/message")
def customer_message(ref: UUID, body: Text, actor=Depends(auth)):
    if actor.operator:
        raise HTTPException(403)
    with engine.connect() as db:
        case = scoped(db, actor, ref)
    if body.text == "Request a person":
        with engine.begin() as db:
            case = scoped(db, actor, ref, True)
            if (
                case.state not in ("silent", "pending", "uncertain", "done", "closed")
                and case.owner == "bot"
                and not service.suppressed(db, case.tenant, case.customer)
            ):
                run(
                    db,
                    "UPDATE cases SET owner='desk',revision=revision+1 WHERE id=:c",
                    c=case.id,
                )
                run(
                    db,
                    "UPDATE jobs SET state='cancelled' WHERE state='pending' AND case_id=:c",
                    c=case.id,
                )
                service.audit(db, case.id, "customer", body.text)
                service.audit(db, case.id, "handoff")
        return {"messages": []}
    return service.turn(
        case.id,
        body.text,
        courier,
        channel=case.channel,
        expected_revision=body.revision,
    )


# Human messages use reviewed content so no operator can promise a refund or arrival time.
REPLIES = {
    "checking": "I’m checking your delivery details now.",
    "slot": "Which day and time slot would work for you?",
    "thanks": "Thank you. I’ve noted your request.",
    "hi": "मैं आपकी डिलीवरी की जानकारी देख रहा हूँ।",
    "ta": "உங்கள் விநியோக விவரங்களைச் சரிபார்க்கிறேன்.",
    "hinglish": "Main aapki delivery details check kar raha hoon.",
}


@router.post("/case/{ref}/control")
def control(ref: UUID, body: Change, actor=Depends(desk)):
    action = body.action
    with engine.begin() as db:
        case = scoped(db, actor, ref, True)
        cid = case.id
        if case.state == "silent" or service.suppressed(db, case.tenant, case.customer):
            raise HTTPException(409)
        if (
            action == "open"
            and case.state == "new"
            and case.channel == "import"
            and actor.role == "operator"
        ):
            awb = unseal(case.source)["awb"]
        elif case.state == "new":
            raise HTTPException(409)
        elif action == "retry" and case.state in ("pending", "uncertain"):
            run(
                db,
                "UPDATE operations SET lease=now() WHERE case_id=:c AND state='uncertain'",
                c=cid,
            )
        elif (
            action == "take"
            and case.owner in ("bot", "desk")
            and case.state not in ("pending", "done", "closed")
        ):
            run(
                db,
                "UPDATE cases SET owner='human',revision=revision+1 WHERE id=:c",
                c=cid,
            )
            run(
                db,
                "UPDATE jobs SET state='cancelled' WHERE case_id=:c AND state='pending'",
                c=cid,
            )
        elif (
            action == "release"
            and case.owner == "human"
            and case.state not in ("pending", "uncertain", "done", "closed")
        ):
            run(
                db,
                "UPDATE cases SET owner='bot',revision=revision+1,proposal=NULL,state='open' WHERE id=:c",
                c=cid,
            )
        elif action == "reply" and case.owner == "human" and body.text in REPLIES:
            service.audit(db, cid, "operator", REPLIES[body.text])
        else:
            raise HTTPException(409)
        service.audit(db, cid, action, {"operator": str(actor.operator)})
    if action == "open":
        service.start(os.environ["OPS_TMS_KEY"], awb, channel="web")
    return {"ok": True}


@router.put("/brand/{ref}")
def configure(ref: UUID, body: Brand, actor=Depends(desk)):
    with engine.begin() as db:
        case = scoped(db, actor, ref)
        run(
            db,
            """INSERT INTO brands VALUES(:t,:b,CAST(:p AS jsonb)) ON CONFLICT(tenant,brand) DO UPDATE SET policy=excluded.policy""",
            t=case.tenant,
            b=unseal(case.source)["brand"],
            p=body.model_dump_json(),
        )
        service.audit(db, case.id, "brand_updated", {"operator": str(actor.operator)})
    return {"ok": True}
