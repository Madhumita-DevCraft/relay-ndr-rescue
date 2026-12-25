"""One in-process scheduler. Row locks arbitrate timers, leases protect recovery."""

from datetime import datetime, timezone
from uuid import UUID

from .actions import allowed, verified
from .language import say
from .service import audit, dispatch, finish, lock_for, response, suppressed, today
from .store import engine, run, unseal
from .timing import due_action
from .tms import TMS, Rejected, Uncertain


def timers(now: datetime, case_id: str | None = None) -> int:
    count = 0
    for _ in range(100):
        with engine.begin() as db:
            job = run(
                db,
                """SELECT c.*,j.kind,j.revision AS expected,t.expires FROM jobs j JOIN cases c ON c.id=j.case_id
                JOIN tenants t ON t.id=c.tenant WHERE j.state='pending' AND j.due<=:now AND j.case_id=coalesce(:cid,j.case_id) ORDER BY j.due
                LIMIT 1 FOR UPDATE OF c,j SKIP LOCKED""",
                now=now,
                cid=case_id,
            ).first()
            if not job:
                break
            kind = due_action(
                job.kind,
                job.state,
                job.owner,
                job.revision,
                job.expected,
                job.expires <= now or suppressed(db, job.tenant, job.customer),
            )
            if kind == "reminder":
                response(db, job.id, say(job.lang, "reminder"))
            if kind == "handoff":
                run(db, "UPDATE cases SET owner='desk' WHERE id=:c", c=job.id)
            audit(db, job.id, kind)
            run(
                db,
                "UPDATE jobs SET state=:s WHERE case_id=:c AND kind=:k",
                s="cancelled" if kind == "cancelled" else "done",
                c=job.id,
                k=job.kind,
            )
            count += 1
    return count


def recover(now: datetime, make=TMS, clock=today) -> bool:
    with engine.begin() as db:
        row = run(
            db,
            """SELECT o.*,c.tenant,c.awb,c.source,t.credential FROM operations o JOIN cases c ON o.case_id=c.id
        JOIN tenants t ON t.id=c.tenant WHERE o.state IN ('pending','uncertain') AND o.lease<=:now
        ORDER BY o.lease LIMIT 1 FOR UPDATE OF o SKIP LOCKED""",
            now=now,
        ).first()
        if not row:
            return False
        run(
            db,
            "UPDATE operations SET lease=now()+interval '3 minutes' WHERE id=:o",
            o=str(row.id),
        )
    with lock_for(row.tenant, row.awb):
        with engine.connect() as db:
            if run(
                db, "SELECT state FROM operations WHERE id=:o", o=str(row.id)
            ).scalar_one() not in ("pending", "uncertain"):
                return False
        op = UUID(str(row.id))
        payload, before = unseal(row.payload), unseal(row.prior)
        tms = make(unseal(row.credential))
        awb = unseal(row.source)["awb"]
        try:
            fresh = tms.shipment(awb)
            if verified(before, fresh, payload, row.action) or (
                row.action == "opt_out" and fresh.get("opted_out")
            ):
                finish(row.case_id, op, row.action, payload, "verified", fresh)
            elif (
                row.action == "opt_out" or (row.attempts < 3 and fresh == before)
            ) and allowed(row.action, fresh, payload, clock(), tms):
                dispatch(tms, awb, row.case_id, op, row.action, payload, before)
            else:
                with engine.begin() as db:
                    run(
                        db,
                        "UPDATE operations SET state='uncertain',lease=NULL WHERE id=:o",
                        o=str(op),
                    )
                    audit(db, row.case_id, "manual_review")
        except (Rejected, Uncertain):
            with engine.begin() as db:
                audit(db, row.case_id, "reconcile_unavailable")
    return True


def tick():
    from .demo import courier

    now = datetime.now(timezone.utc)
    timers(now)
    recover(now, courier)
