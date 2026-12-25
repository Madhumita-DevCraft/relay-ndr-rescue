from datetime import date, timedelta
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from relay.api import create
from relay.service import eligible, today, verified
from relay.store import engine, run, unseal
from relay.tms import TMS, Budget, Rejected, Uncertain

BASE = "/api/eval/conversations"


def reply(data, code=200):
    return httpx.Response(code, json=data, headers={"Retry-After": "7"})


def stub(*args):
    now = [0.0]

    def sleep(n):
        now[0] += n

    return TMS("synthetic", Mock(side_effect=args), Budget(lambda: now[0], sleep)), now


def test_read_retry():
    t, now = stub(
        httpx.ReadTimeout("test"),
        reply({}, 500),
        reply({}, 429),
        reply({"awb": "A", "timeline": []}),
    )
    assert t.shipment("A")["awb"] == "A"
    assert now[0] >= 11
    assert t.send.call_count == 4


@pytest.mark.parametrize("code", [302, 400, 422])
def test_rejection(code):
    t, _ = stub(reply({}, code))
    with pytest.raises(Rejected):
        t.book("A", {}, uuid4())
    assert t.send.call_count == 1
    with pytest.raises(Rejected):
        t.shipment("../B")


def test_pins():
    t, _ = stub(
        reply({"valid": True, "serviceable": False}),
        reply({"valid": True, "serviceable": True}),
    )
    assert not t.serves("12345")
    assert not t.serves("123456")
    assert t.serves("654321")
    assert t.send.call_count == 2
    t, _ = stub(*[reply({}, 500)] * 4)
    with pytest.raises(Uncertain):
        t.serves("654321")


def test_pages():
    def page(ids, n):
        return reply({"data": [{"ndr_id": i} for i in ids], "next_page": n})

    t, _ = stub(page("A", 2), page("AB", None))
    assert [len(p) for p in t.pages()] == [1, 1]
    assert t.duplicates == 1
    t, _ = stub(page("A", 1))
    with pytest.raises(Uncertain):
        list(t.pages())


def test_dates():
    sat = date(2026, 12, 26)
    assert [eligible(sat + timedelta(days=i), sat) for i in range(5)] == [
        True,
        False,
        True,
        True,
        False,
    ]


def test_disabled_and_redacted(caplog):
    assert TestClient(create(False)).post(BASE).status_code == 404
    api = TestClient(create(True))
    r = api.post(BASE, json={"awb": "../", "tms_api_key": "secretCanary"})
    assert r.status_code == 422 and "secretCanary" not in r.text + caplog.text
    assert api.get("/ready").json() == {"ready": True}


@pytest.mark.parametrize("mode", ["lost", "ok", "missing", "stop"])
def test_booking(monkeypatch, mode):
    api = TestClient(create(True))
    token = uuid4().hex
    start = {"awb": "A", "tms_api_key": token}
    effects = []
    state = {
        "awb": "A",
        "timeline": [],
        "status": "NDR",
        "opted_out": False,
        "next_attempt": None,
    }

    def server(method, url, **kw):
        assert kw["headers"]["Authorization"] == "Bearer " + token
        if url.endswith("/ndr"):
            assert kw["params"]["awb"] == "A"
            return reply(
                {
                    "data": [
                        {
                            "awb": "A",
                            "ndr_id": "N",
                            "reason_code": "CUSTOMER_NOT_REACHABLE",
                        }
                    ],
                    "next_page": None,
                }
            )
        if method == "GET":
            return reply(state)
        if url.endswith("/opt-out"):
            assert mode == "stop" and kw["json"] == {}
            state.update(opted_out=True, timeline=[{"event": "OPT_OUT"}])
            return reply({})
        effects.append(kw["headers"]["Idempotency-Key"])
        if mode != "missing":
            state.update(
                status="REATTEMPT_SCHEDULED",
                timeline=[{"event": "REATTEMPT_SCHEDULED"}],
                next_attempt={k: kw["json"][k] for k in ("date", "slot")},
            )
        if mode == "lost":
            raise httpx.ReadTimeout("after commit")
        return reply({})

    budget = stub()[0].budget
    original = TMS.__init__
    monkeypatch.setattr(
        TMS,
        "__init__",
        lambda self, key: original(self, key, server, budget),
    )
    result = api.post(BASE, json=start).json()
    assert set(result) == {"conversation_id", "messages"} and set(
        result["messages"][0]
    ) == {"text"}
    cid = result["conversation_id"]
    assert api.post(BASE, json=start).json() == {"conversation_id": cid, "messages": []}

    def say(msg):
        r = api.post(f"{BASE}/{cid}/messages", json={"text": msg})
        assert r.status_code == 200 and set(r.json()) == {"messages"}
        return r.json()["messages"]

    say("yes")
    day = next(
        today() + timedelta(days=i)
        for i in (1, 2)
        if eligible(today() + timedelta(days=i), today())
    )
    assert str(day) in say(f"{day} evening")[0]["text"]
    assert not effects
    if mode == "stop":
        assert say("STOP") == say("yes") == [] and not effects and state["opted_out"]
        return
    result = say("yes")[0]["text"]
    if mode == "missing":
        assert "review" in result and "review" in say("yes")[0]["text"]
    else:
        assert "Booked" in result and say("yes") == []
    with engine.connect() as db:
        op = run(db, "SELECT * FROM operations WHERE case_id=:c", c=cid).one()
        assert effects == [str(op.id)]
        assert (
            run(
                db,
                "SELECT count(*) FROM timeline WHERE case_id=:c AND kind='attempt'",
                c=cid,
            ).scalar_one()
            == 1
        )
        assert unseal(op.payload)["slot"] == "evening"
        assert op.state == ("uncertain" if mode == "missing" else "verified")
        assert not verified(state, state, unseal(op.payload))
