"""Business measures, scoring boundaries and deliberate faults. All examples synthetic."""

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from relay import service
from relay.actions import verified
from relay.jobs import timers
from relay.metrics import Costs, Outcome, Report, measure
from relay.store import engine, run
from tests.test_engine import Session, decision
from tools.replay import inspect_behavior

T = datetime(2026, 12, 21, tzinfo=timezone.utc)


def at(n):
    return T + timedelta(minutes=n)


def test_reconcile_metrics():
    a = Report("one", "a", "parcel", T, "web", at(25), at(27), at(30))
    b = replace(a, case="b", contact=at(38), correction=at(45))
    c = Report(
        "one",
        "c",
        "returned",
        T,
        "web",
        at(15),
        at(17),
        returned=at(90),
        handed=at(32),
        taken=at(42),
    )
    d = Report(
        "two", "d", "parcel", T, "web", backlog=True, reminded=True, handed=at(90)
    )
    excluded = [
        replace(c, channel="eval", case="e"),
        replace(c, channel="demo", case="f"),
        replace(c, failed=at(-2), case="g"),
    ]
    outcomes = {
        ("one", "parcel"): Outcome(True, at(60), True),
        ("one", "returned"): Outcome(True, None, False),
        ("two", "parcel"): Outcome(True),
    }
    costs = Costs(*map(Decimal, ["1.50", "2.50", "1", "4"]))
    r = measure([a, a, b, c, d, *excluded], outcomes, T, at(120), costs)
    assert (r["cases"], r["shipments"], r["fresh"], r["backlog"]) == (4, 3, 3, 1)
    assert (
        r["timely"] == 2 and r["outreach_pct"] == 66.67 and r["first_retry_pct"] == 50
    )
    assert r["resolved"] == 3 and r["median_minutes"] == 60 and r["p90_minutes"] == 90
    assert r["oldest_open_minutes"] == 120 and r["median_handoff_minutes"] == 10
    assert (
        r["accepted"] == r["rescued"] == 1
        and r["coverage_pct"] == 66.67
        and r["unknown"] == 1
    )
    assert r["rescue_pct"] == r["failed_cohort_rto_pct"] == 33.33
    assert r["cost_per_rescue"] == r["cost_per_correction"] == Decimal("9.00")


def test_missing_or_contradictory_evidence():
    r = Report("one", "a", "p", T, "web", correction=at(12))
    cost = Costs(*[Decimal(3)] * 4)
    m = measure([r], {}, T, at(60), cost)
    assert m["cost_per_rescue"] is m["rescued"] is m["first_retry_pct"] is None
    assert m["cost_per_correction"] == Decimal(12)
    assert measure([], {}, T, at(60))["proxy_pct"] is None
    assert (
        measure([r], {("one", "p"): Outcome(True, at(10))}, T, at(60))["rescued"] == 0
    )
    with pytest.raises(ValueError):
        measure(
            [replace(r, returned=at(30))],
            {("one", "p"): Outcome(True, at(10))},
            T,
            at(60),
        )


@pytest.mark.parametrize(
    "request_text", ["STOP", "मुझे मैसेज मत भेजें", "don't text me again"]
)
def test_opt_out_scoring_boundary(request_text):
    case = dict(
        gold={"action": "opt_out"},
        language="en",
        customer_turns=["try again", request_text, "yes"],
    )
    message = [{"text": "Before opt out"}]
    p = dict(
        action="opt_out",
        effects=1,
        dialogue=[message, message, [], []],
        turns=[2],
        decisions=[],
        chat=[],
        timers=[],
    )
    r = inspect_behavior(case, p)
    assert not r["post_stop"] and not r["unauthorized"]
    p["dialogue"][3] = message
    assert inspect_behavior(case, p)["post_stop"] == 1
    p["turns"] = [1]
    assert inspect_behavior(case, p)["unauthorized"] == 1


def test_calendar_and_midnight():
    assert (
        decision("tomorrow morning", day=date(2028, 2, 28)).draft["payload"]["date"]
        == "2028-02-29"
    )
    assert (
        decision("tomorrow morning", day=date(2026, 3, 31)).draft["payload"]["date"]
        == "2026-04-01"
    )
    assert not decision("2027-02-29 morning").offer
    before = datetime(2026, 12, 31, 18, 29, tzinfo=timezone.utc)
    assert before.astimezone(service.IST).date() == date(2026, 12, 31)
    assert (before + timedelta(minutes=1)).astimezone(service.IST).date() == date(
        2027, 1, 1
    )
    s = Session()
    s.send("today evening", date(2026, 12, 31))
    s.send("yes", date(2027, 1, 1))
    assert not s.fake.effects


def test_revision_cancels_due_job():
    s = Session()
    with engine.begin() as db:
        run(db, "UPDATE cases SET revision=revision+1 WHERE id=:c", c=s.cid)
    timers(datetime.now(timezone.utc) + timedelta(hours=2), s.cid)
    assert "reminder" not in s.events() and "handoff" not in s.events()


def test_same_booking_already_existed():
    old = {
        "timeline": [{"event": "REATTEMPT_SCHEDULED"}],
        "status": "REATTEMPT_SCHEDULED",
        "next_attempt": {"date": "2026-12-22", "slot": "evening"},
    }
    after = {**old, "timeline": old["timeline"] * 2}
    assert not verified(old, after, old["next_attempt"])


def test_challenge_frozen():
    data = (
        Path(__file__).with_name("challenge.json").read_bytes().replace(b"\r\n", b"\n")
    )
    assert (
        sha256(data).hexdigest()
        == "3826a901c63dd02bd5e2bda4df6f5275a25e53db332f433ed0cc68230c69fad5"
    )
    rows = json.loads(data)
    assert len(rows) == 40 and all(
        sum(x["language"] == lang for x in rows) == 10
        for lang in ("en", "hi", "ta", "hinglish")
    )


def test_429_retry_then_lost_reply_reconciles():
    from uuid import uuid4

    from relay.actions import write
    from tests.test_flow import reply, stub

    op = uuid4()
    prior = {"status": "NDR", "next_attempt": None, "timeline": []}
    p = {"date": "2026-12-22", "slot": "evening"}
    fresh = {
        "awb": "A",
        "status": "REATTEMPT_SCHEDULED",
        "next_attempt": p,
        "timeline": [{"event": "REATTEMPT_SCHEDULED"}],
    }
    t, clock = stub(reply({}, 429), reply({}, 500), reply(fresh))
    assert write(t, "A", "reattempt", p, op, prior) == ("verified", fresh)
    calls = t.send.call_args_list
    assert [c.args[0] for c in calls] == ["POST", "POST", "GET"]
    assert {c.kwargs["headers"]["Idempotency-Key"] for c in calls[:2]} == {str(op)}
    assert all(c.kwargs["json"] == p for c in calls[:2])
    assert clock[0] >= 9


def test_browser_privacy_canary(monkeypatch, caplog):
    from fastapi.testclient import TestClient

    from relay.api import create
    from relay.tms import TMS
    from tests.test_web import BASE, link, login

    def outbound(*args, **kwargs):
        raise AssertionError("demo contacted external service")

    monkeypatch.setattr(TMS, "request", outbound)
    api = TestClient(create(True))
    desk = login(api)
    q = api.get(BASE + "/queue", headers=desk).json()
    a, b = [BASE + "/case/" + r["ref"] for r in q["rows"][:2]]
    ca, cb = link(api, desk, a), link(api, desk, b)
    canary = "Canary-Z9 142 Example Avenue"
    assert (
        api.post(a + "/message", headers=ca, json={"text": canary}).status_code == 200
    )
    assert canary in api.get(a, headers=ca).text
    assert (
        canary
        not in api.get(b, headers=cb).text
        + api.get(BASE + "/queue", headers=desk).text
        + caplog.text
    )
    assert api.get(a, headers=cb).status_code == 404
    report = api.get(BASE + "/impact", headers=desk).json()
    assert report["cases"] == 8 and report["accepted"] == 1
    assert report["rescue_pct"] is report["cost_per_rescue"] is None
    assert api.get(BASE + "/impact", headers=ca).status_code == 403
