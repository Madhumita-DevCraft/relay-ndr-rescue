"""Cohort measures. All input instants must be timezone-aware.

The caller supplies a fixed period of failed attempts and any independently
observed downstream outcomes. Never infer delivery from a booking.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from math import ceil
from statistics import median


@dataclass(frozen=True)
class Report:
    tenant: str
    case: str
    awb: str
    failed: datetime
    channel: str
    contact: datetime | None = None
    reply: datetime | None = None
    correction: datetime | None = None
    returned: datetime | None = None
    opt_out: bool = False
    closed: bool = False
    reminded: bool = False
    handed: datetime | None = None
    taken: datetime | None = None
    backlog: bool = False


@dataclass(frozen=True)
class Outcome:
    mature: bool = False
    delivered: datetime | None = None
    first_retry_success: bool | None = None


@dataclass(frozen=True)
class Costs:
    model: Decimal
    channel: Decimal
    hosting: Decimal
    human: Decimal

    def per(self, count: int):
        total = self.model + self.channel + self.hosting + self.human
        return (total / count).quantize(Decimal("0.01")) if count else None


def percent(n: int, d: int):
    return round(n * 100 / d, 2) if d else None


def measure(
    records: list[Report],
    outcomes: dict[tuple[str, str], Outcome],
    start: datetime,
    end: datetime,
    costs: Costs | None = None,
    channel: str = "web",
):
    if start >= end or channel not in ("web", "demo"):
        raise ValueError("Invalid cohort")
    cases = {
        (r.tenant, r.case): r
        for r in records
        if r.channel == channel and start <= r.failed < end
    }
    shipments: dict[tuple[str, str], list[Report]] = {}
    durations = []
    ages = []
    delays = []
    contacted = replies = timely = fresh = reminders = handoffs = stopped = closed = 0
    for r in cases.values():
        key = (r.tenant, r.awb)
        shipments.setdefault(key, []).append(r)
        contact = r.contact is not None and r.failed <= r.contact <= end
        contacted += int(contact)
        replies += int(r.reply is not None and r.failed <= r.reply <= end)
        if not r.backlog:
            fresh += 1
            timely += int(
                contact
                and r.contact is not None
                and r.contact - r.failed <= timedelta(minutes=30)
            )
        stopped += int(r.opt_out)
        closed += int(r.closed)
        reminders += int(r.reminded)
        handoffs += int(r.handed is not None)
        if r.taken and r.handed and r.handed <= r.taken <= end:
            delays.append((r.taken - r.handed).total_seconds() / 60)
        terminal = r.returned or outcomes.get(key, Outcome()).delivered
        if terminal and r.failed <= terminal <= end:
            durations.append((terminal - r.failed).total_seconds() / 60)
        else:
            ages.append((end - r.failed).total_seconds() / 60)
    mature = rescued = returned = known = completed = success = accepted = 0
    for key, group in shipments.items():
        result = outcomes.get(key, Outcome())
        dates = [
            r.correction
            for r in group
            if r.correction and r.failed <= r.correction <= end
        ]
        accepted += int(bool(dates))
        if result.first_retry_success is not None:
            completed += 1
            success += int(result.first_retry_success)
        if not result.mature:
            continue
        mature += 1
        rto = any(r.returned and r.failed <= r.returned <= end for r in group)
        delivered = result.delivered
        if delivered and not min(r.failed for r in group) <= delivered <= end:
            delivered = None
        if rto and delivered:
            raise ValueError("Conflicting terminal evidence")
        known += int(bool(rto or delivered))
        returned += int(rto)
        rescued += int(bool(dates and delivered and min(dates) < delivered))
    return dict(
        cases=len(cases),
        shipments=len(shipments),
        contacted=contacted,
        replies=replies,
        fresh=fresh,
        backlog=len(cases) - fresh,
        timely=timely,
        outreach_pct=percent(timely, fresh),
        resolved=len(durations),
        median_minutes=median(durations) if durations else None,
        p90_minutes=sorted(durations)[ceil(0.9 * len(durations)) - 1]
        if durations
        else None,
        oldest_open_minutes=max(ages, default=None),
        median_handoff_minutes=median(delays) if delays else None,
        handoffs=handoffs,
        opt_outs=stopped,
        closed=closed,
        reminded=reminders,
        accepted=accepted,
        proxy_pct=percent(accepted, len(shipments)),
        mature=mature,
        coverage_pct=percent(known, mature),
        unknown=mature - known,
        rescued=rescued if known else None,
        rescue_pct=percent(rescued, mature) if known else None,
        failed_cohort_rto_pct=percent(returned, mature) if known else None,
        first_retry_pct=percent(success, completed),
        completed_retries=completed,
        cost_per_rescue=costs.per(rescued) if costs else None,
        cost_per_correction=costs.per(accepted) if costs else None,
    )
