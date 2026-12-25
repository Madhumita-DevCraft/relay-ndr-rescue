from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from relay import service
from relay.api import create
from relay.store import engine, run

BASE = "/api/web"


def login(api):
    r = api.post(BASE + "/sessions", json={})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


@pytest.fixture(scope="module")
def workspace():
    api = TestClient(create(True))
    desk = login(api)
    q = api.get(BASE + "/queue", headers=desk).json()
    assert q["role"] == "demo" and len(q["rows"]) == 8
    assert api.get(
        BASE + "/queue", headers=desk, params={"since": q["version"]}
    ).json() == {"same": True}
    return api, desk, [BASE + "/case/" + r["ref"] for r in q["rows"]]


def link(api, desk, path):
    return {
        "Authorization": "Bearer "
        + api.post(path + "/link", headers=desk).json()["token"]
    }


def test_isolation(workspace):
    api, desk, paths = workspace
    c = link(api, desk, paths[0])
    assert api.get(BASE + "/queue").status_code == 401
    assert api.get(BASE + "/queue", headers=c).status_code == 403
    assert api.get(paths[1], headers=c).status_code == 404
    assert api.get(paths[0], headers=login(api)).status_code == 404
    assert (
        api.post(paths[0] + "/control", json={"action": "take"}, headers=c).status_code
        == 403
    )
    d = api.get(paths[0], headers=c).json()
    assert "name" not in d and not d["operations"]
    assert all(e["kind"] in ("customer", "agent", "operator") for e in d["events"])
    with engine.connect() as db:
        cid = run(db, "SELECT id FROM cases WHERE ref=:r", r=d["ref"]).scalar_one()
    assert (
        api.post(
            "/api/eval/conversations/" + cid + "/messages", json={"text": "yes"}
        ).status_code
        == 404
    )


def test_takeover_race(workspace, monkeypatch):
    api, desk, paths = workspace
    path = paths[4]
    c = link(api, desk, path)
    waiting, release = Event(), Event()
    original = service.decide

    def slow(*args):
        waiting.set()
        assert release.wait(8)
        return original(*args)

    monkeypatch.setattr(service, "decide", slow)

    def act(action, text=""):
        return api.post(
            path + "/control", headers=desk, json={"action": action, "text": text}
        )

    with ThreadPoolExecutor(1) as pool:
        req = pool.submit(
            api.post, path + "/message", headers=c, json={"text": "tomorrow morning"}
        )
        assert waiting.wait(4)
        try:
            assert act("take").status_code == 200
        finally:
            release.set()
        assert req.result().json() == {"messages": []}
    assert api.get(path, headers=desk).json()["owner"] == "human"
    assert act("reply", "I promise a refund").status_code == 409
    assert act("reply", "checking").status_code == 200
    assert api.get(path, headers=c).json()["events"][-1]["kind"] == "operator"
    assert act("release").status_code == 200
    assert act("reply", "checking").status_code == 409


def test_brand_controls_and_stop(workspace):
    api, desk, paths = workspace
    path = paths[5]
    c = link(api, desk, path)
    policy = {"actions": ["address_update"], "languages": ["en"], "tone": "brief"}
    assert (
        api.put(
            path.replace("/case/", "/brand/"), json=policy, headers=desk
        ).status_code
        == 200
    )

    def post(msg):
        return api.post(path + "/message", json={"text": msg}, headers=c).json()[
            "messages"
        ]

    assert "review" in post("switch to prepaid")[0]["text"]
    assert not post("STOP")
    assert api.get(path, headers=desk).json()["state"] == "silent"
    assert (
        api.post(path + "/control", headers=desk, json={"action": "take"}).status_code
        == 409
    )


def test_demo_metrics(workspace):
    api, desk, paths = workspace
    path = paths[7]
    c = link(api, desk, path)
    for msg in ("return to sender", "yes"):
        assert (
            api.post(path + "/message", headers=c, json={"text": msg}).status_code
            == 200
        )
    rows = api.get(BASE + "/queue", headers=desk).json()["rows"]
    assert rows[7]["resolved"] and not rows[7]["corrected"]
    assert rows[6]["corrected"] and not rows[6]["resolved"]
