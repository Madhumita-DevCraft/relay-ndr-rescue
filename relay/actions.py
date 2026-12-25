from datetime import date
from uuid import UUID

from .policy import eligible
from .tms import TMS, Rejected, Uncertain

PATHS = {
    "reattempt": "reattempt",
    "address_update": "address",
    "prepaid": "payment-mode",
    "rto": "rto",
    "opt_out": "opt-out",
}


def allowed(action: str, s: dict, p: dict, now: date, tms: TMS) -> bool:
    if action == "opt_out":
        return True
    if s.get("status") != "NDR" or s.get("opted_out") is not False:
        return False
    if action == "reattempt":
        return (
            "next_attempt" in s
            and s["next_attempt"] is None
            and eligible(date.fromisoformat(p["date"]), now)
            and p["slot"] in ("morning", "afternoon", "evening")
        )
    if action == "prepaid":
        return s.get("payment_mode") == "COD" and p == {"mode": "prepaid"}
    if action == "address_update":
        return all(
            p.get(k) for k in ("line1", "landmark", "city", "pincode")
        ) and tms.serves(p["pincode"])
    return action == "rto" and bool(p.get("reason"))


def changed(action: str, s: dict, p: dict) -> bool:
    if action == "reattempt":
        return s.get("status") == "REATTEMPT_SCHEDULED" and s.get("next_attempt") == {
            k: p[k] for k in ("date", "slot")
        }
    if action == "address_update":
        return all(s.get("address", {}).get(k) == v for k, v in p.items())
    if action == "rto":
        return s.get("status") in ("RTO", "RTO_CONFIRMED", "RTO_INITIATED")
    if action == "prepaid":
        return s.get("payment_mode", "").upper() in ("PREPAID_PENDING", "PREPAID")
    return action == "opt_out" and s.get("opted_out") is True


def verified(
    before: dict, after: dict, payload: dict, action: str = "reattempt"
) -> bool:
    old, new = before.get("timeline", []), after.get("timeline", [])
    if not changed(action, after, payload) or changed(action, before, payload):
        return False
    if len(new) != len(old) + 1 or new[:-1] != old:
        return False

    event = new[-1].get("event", "").upper()
    return (
        event
        in {
            "reattempt": {"REATTEMPT_SCHEDULED"},
            "address_update": {"ADDRESS_UPDATED"},
            "prepaid": {"PAYMENT_LINK_SENT", "PAYMENT_MODE_CHANGED"},
            "rto": {"RTO", "RTO_CONFIRMED", "RTO_INITIATED"},
            "opt_out": {"CUSTOMER_OPTED_OUT", "OPTED_OUT", "OPT_OUT"},
        }[action]
    )


def write(tms: TMS, awb: str, action: str, payload: dict, op: UUID, before: dict):
    try:
        tms.mutate(awb, PATHS[action], payload, op)
    except Rejected:
        return "rejected", None
    except Uncertain:
        pass
    try:
        after = tms.shipment(awb)
        return (
            "verified" if verified(before, after, payload, action) else "uncertain"
        ), after
    except (Rejected, Uncertain):
        return "uncertain", None
