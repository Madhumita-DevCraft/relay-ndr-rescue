"""Isolated, persistent courier simulation for browser trials only."""

from datetime import datetime, timedelta, timezone

from .store import engine, fingerprint, run, seal, unseal
from .tms import Rejected

SEEDS = [
    ("Asha Rao", "Mira Home", "CUSTOMER_NOT_REACHABLE", "en", "Pune"),
    ("Kabir Sen", "Orbit Goods", "ADDRESS_ISSUE", "hinglish", "Delhi"),
    ("Nila Devi", "Mira Home", "COD_NOT_READY", "ta", "Chennai"),
    ("Rohan Das", "Field & Co", "CUSTOMER_REFUSED", "hi", "Jaipur"),
    ("Ira Shah", "Orbit Goods", "FUTURE_DELIVERY_REQUESTED", "en", "Mumbai"),
    ("Leela Roy", "Field & Co", "ADDRESS_ISSUE", "en", "Kolkata"),
    ("Vikram B", "Mira Home", "COD_NOT_READY", "en", "Hyderabad"),
    ("Sara Ali", "Orbit Goods", "CUSTOMER_NOT_REACHABLE", "en", "Surat"),
]


def seed(tenant):
    now = datetime.now(timezone.utc)
    with engine.begin() as db:
        for i, (name, brand, reason, lang, city) in enumerate(SEEDS):
            awb = f"DLV{842061 + i * 137}"
            address = {"city": city}
            event = dict(
                awb=awb,
                ndr_id=f"REPORT-{i}",
                brand=brand,
                customer={"name": name, "preferred_language": lang},
                address=address,
                reason_code=reason,
                attempt_no=1,
                attempted_at=(now - timedelta(minutes=4 + i * 5)).isoformat(),
                payment_mode="COD",
            )
            state = dict(
                awb=awb,
                status="NDR",
                payment_mode="COD",
                opted_out=False,
                next_attempt=None,
                address=address,
                timeline=[],
            )
            run(
                db,
                "INSERT INTO demo_parcels VALUES(:t,:a,:e,:s)",
                t=tenant,
                a=awb,
                e=seal(event),
                s=seal(state),
            )


class Demo:
    def __init__(self, key: str):
        self.tenant = fingerprint(key)
        self.on_attempt = lambda n: None

    def _get(self, awb):
        with engine.connect() as db:
            row = run(
                db,
                "SELECT * FROM demo_parcels WHERE tenant=:t AND awb=:a",
                t=self.tenant,
                a=awb,
            ).first()
            if not row:
                raise Rejected()
            return row

    def pages(self, awb):
        yield [unseal(self._get(awb).source)]

    def shipment(self, awb):
        return unseal(self._get(awb).snapshot)

    def serves(self, pin):
        return pin in {"411021", "560034", "400050"}

    def mutate(self, awb, path, p, op):
        self.on_attempt(1)
        with engine.begin() as db:
            if not run(
                db,
                "INSERT INTO demo_effects VALUES(:o) ON CONFLICT DO NOTHING RETURNING id",
                o=str(op),
            ).first():
                return
            s = unseal(
                run(
                    db,
                    "SELECT snapshot FROM demo_parcels WHERE tenant=:t AND awb=:a FOR UPDATE",
                    t=self.tenant,
                    a=awb,
                ).scalar_one()
            )
            event = {
                "reattempt": "REATTEMPT_SCHEDULED",
                "address": "ADDRESS_UPDATED",
                "payment-mode": "PAYMENT_LINK_SENT",
                "rto": "RTO_CONFIRMED",
                "opt-out": "CUSTOMER_OPTED_OUT",
            }[path]
            if path == "reattempt":
                s.update(status=event, next_attempt={k: p[k] for k in ("date", "slot")})
            elif path == "address":
                s.update(address=p)
            elif path == "payment-mode":
                s.update(payment_mode="PREPAID_PENDING")
            elif path == "rto":
                s.update(status=event)
            else:
                s.update(opted_out=True)
            s["timeline"].append(
                {"event": event, "at": datetime.now(timezone.utc).isoformat()}
            )
            run(
                db,
                "UPDATE demo_parcels SET snapshot=:s WHERE tenant=:t AND awb=:a",
                s=seal(s),
                t=self.tenant,
                a=awb,
            )


def courier(token: str):
    from .tms import TMS

    return Demo(token) if token.startswith("demo:") else TMS(token)
