"""Release boundaries that should survive changes to wording or transport."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from relay.api import create
from relay.policy import eligible
from relay.service import today
from relay.tms import TMS
from tests.test_engine import decision
from tests.test_web import BASE, link, login
from tools.replay import inspect_behavior


def test_shared_rate_budget():
    assert TMS("shared").budget is TMS("shared").budget
    assert TMS("shared").budget is not TMS("another").budget


def test_customer_projection_and_stale_approval():
    api = TestClient(create(True))
    desk = login(api)
    ref = api.get(BASE + "/queue", headers=desk).json()["rows"][0]["ref"]
    path = BASE + "/case/" + ref
    c = link(api, desk, path)

    def read():
        return api.get(path, headers=c).json()

    def send(msg, rev):
        return api.post(
            path + "/message", headers=c, json={"text": msg, "revision": rev}
        )

    day = next(d for i in (1, 2) if eligible(d := today() + timedelta(days=i), today()))
    assert send(f"{day} morning", read()["revision"]).is_success
    a = read()
    assert a["state"] == "offered" and "receipt" not in a
    assert send("evening", a["revision"]).is_success
    assert not send("yes", a["revision"]).is_success
    b = read()
    assert b["state"] == "offered" and "receipt" not in b
    assert send("yes", b["revision"]).is_success
    done = read()
    ticket = done["receipt"]
    assert ticket["action"] == "reattempt" and ticket["date"] == str(day)
    assert ticket["slot"] == "evening" and ticket["finished"]
    assert not done["operations"] and set(ticket) == {
        "action",
        "date",
        "slot",
        "finished",
    }
    assert send("STOP", a["revision"]).json() == {"messages": []}
    assert read()["state"] == "silent" and "receipt" not in read()
    assert send("Request a person", 0).json() == {"messages": []}
    assert read()["state"] == "silent"


@pytest.mark.parametrize(
    "text",
    [
        "next Sunday morning",
        "not tomorrow evening",
        "नहीं चाहिए कल सुबह",
        "நாளை காலை வேண்டாம்",
        "maybe return this",
    ],
)
def test_no_consent_from_uncertain_text(text):
    d = decision(text)
    assert not d.dispatch and not d.offer


@pytest.mark.parametrize(
    "text",
    ["stop sending texts", "msg bhejna band karo", "संदेश भेजना बंद करें", "மெசேஜ் வேண்டாம்"],
)
def test_multilingual_stop_scorer(text):
    case = {
        "gold": {"action": "opt_out"},
        "language": "en",
        "customer_turns": [text, "yes"],
    }
    result = dict(
        kinds=[],
        turns=[1],
        timers=[],
        decisions=[],
        chat=[],
        dialogue=[[{"text": "Hello"}], [], []],
        effects=1,
        action="opt_out",
    )
    assert inspect_behavior(case, result)["behavior"]
    result["dialogue"][2] = [{"text": "Hello again"}]
    assert inspect_behavior(case, result)["post_stop"] == 1


def test_discarded_day_requires_complete_alternative():
    assert not decision("today rehne do, afternoon").offer
    offer = decision("aaj chhod do, kal shaam")
    assert offer.offer and not offer.dispatch
    assert offer.draft["payload"]["slot"] == "evening"


def test_expiry_without_another_login():
    from uuid import uuid4

    from relay.due import main
    from relay.store import engine, register, run

    tenant = register(uuid4().hex)
    with engine.begin() as db:
        run(
            db,
            "UPDATE tenants SET expires=now()-interval '1 minute' WHERE id=:t",
            t=tenant,
        )
    main()
    with engine.connect() as db:
        assert (
            run(db, "SELECT credential FROM tenants WHERE id=:t", t=tenant).scalar_one()
            is None
        )


@pytest.mark.parametrize("negative", ["नहीं", "இல்லை", "Nahi", "No"])
def test_declining_proposal_clears_it(negative):
    offer = decision("tomorrow evening")
    decline = decision(negative, offer.draft, True)
    assert decline.kind == "cancel" and not decline.dispatch and not decline.draft


def test_release_identification(monkeypatch):
    monkeypatch.setenv("RELEASE_SHA", "candidate")
    api = TestClient(create(True))
    assert api.get("/version").json() == dict(revision="candidate", evaluator=True)
    assert TestClient(create(False)).get("/version").json()["evaluator"] is False
