"""Exercise consent and recovery using a fake courier and isolated test rows."""

from datetime import datetime, timezone

import pytest

from relay import jobs
from relay.store import engine, run
from relay.tms import Uncertain
from tests.test_engine import Session, decision
from tools.replay import MONDAY


def test_stop_retry_never_books(monkeypatch):
    s = Session()
    s.send("tomorrow morning")
    original = s.fake.mutate
    calls = []

    def fail(awb, path, body, key):
        calls.append(key)
        raise Uncertain()

    monkeypatch.setattr(s.fake, "mutate", fail)
    assert not s.send("please stop messaging me") and not s.send("yes")
    assert s.operation().state == "uncertain"
    with engine.begin() as db:
        run(
            db,
            "UPDATE operations SET lease=now()-interval '7 days' WHERE case_id=:c",
            c=s.cid,
        )
    monkeypatch.setattr(s.fake, "mutate", original)
    assert jobs.recover(datetime.now(timezone.utc), s.make, lambda: MONDAY)
    assert (
        s.fake.effects == [(calls[0], "opt_out", {})]
        and s.operation().state == "verified"
    )


def test_stop_after_handoff_and_resolution():
    for resolved in (True, False):
        s = Session()
        if resolved:
            s.send("tomorrow morning")
            s.send("yes")
        else:
            with engine.begin() as db:
                run(db, "UPDATE cases SET owner='desk' WHERE id=:c", c=s.cid)
            assert not s.send("return the parcel")
        assert not s.send("STOP")
        assert not s.send("yes")
        assert s.fake.effects[-1][1] == "opt_out"


@pytest.mark.parametrize(
    "line",
    [
        "no return",
        "do not return the parcel",
        "prepaid nahi chahiye",
        "रद्द मत करो",
        "do not reschedule",
        "my OTP is 456789",
        "tomorrow or return",
        "please waive the fee",
        "no prepaid, thanks",
    ],
)
def test_no_consent(line):
    d = decision(line, decision("return it").draft, True)
    assert not d.dispatch and not d.offer


@pytest.mark.parametrize(
    "line",
    [
        "STOP",
        "please unsubscribe",
        "no more messages",
        "message mat karo",
        "मैसेज बंद करें",
        "செய்தி அனுப்பாதீர்கள்",
    ],
)
def test_suppression_language(line):
    d = decision(line)
    assert d.kind == "opt_out" and d.dispatch and not d.reply


def test_unsupported_and_multi_turn():
    a = decision("tomorrow")
    b = decision("evening", a.draft)
    assert not a.offer and b.offer and not b.dispatch
    assert not decision("hola que tal").offer


def test_stop_does_not_confirm_correction():
    s = Session()
    s.send("tomorrow morning")
    s.send("yes, but make it afternoon")
    assert not s.fake.effects
    s.send("yes")
    assert len(s.fake.effects) == 1 and s.fake.effects[0][2]["slot"] == "afternoon"


def test_malformed_credential_never_echoes():
    from fastapi.testclient import TestClient

    from relay.api import create

    api = TestClient(create(True))
    r = api.post(
        "/api/eval/conversations", json={"awb": "DEMO", "tms_api_key": "bad value"}
    )
    assert r.status_code == 404 and "bad value" not in r.text
    assert (
        api.post(
            "/api/eval/conversations/unknown/messages", json={"text": "yes"}
        ).status_code
        == 404
    )


def test_stop_overtakes_waiting_write(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    s = Session()
    s.send("tomorrow afternoon")
    waiting, release = Event(), Event()
    original = s.fake.shipment
    first = [True]

    def slow_lookup(awb):
        if first.pop() if first else False:
            waiting.set()
            assert release.wait(8)
        return original(awb)

    monkeypatch.setattr(s.fake, "shipment", slow_lookup)
    with ThreadPoolExecutor(2) as pool:
        booking = pool.submit(s.send, "yes")
        assert waiting.wait(3)
        try:
            assert pool.submit(s.send, "STOP").result(5) == []
        finally:
            release.set()
        assert booking.result() == []
    assert [e[1] for e in s.fake.effects] == ["opt_out"]


def test_wrong_event_no_success():
    from relay.actions import verified

    before = {"payment_mode": "COD", "timeline": []}
    after = {
        "payment_mode": "PREPAID_PENDING",
        "timeline": [{"event": "PAYMENT_FAILED"}],
    }
    assert not verified(before, after, {"mode": "prepaid"}, "prepaid")
    after["timeline"][0]["event"] = "PAYMENT_LINK_SENT"
    assert verified(before, after, {"mode": "prepaid"}, "prepaid")


def test_chooser_and_ambiguity():
    assert decision("ta").lang == "ta"
    assert decision("hi").lang == "hi"
    assert not decision("I might be available tomorrow evening").offer
