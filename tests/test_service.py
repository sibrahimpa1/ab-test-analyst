import calendar

import pytest

from lift import service as S
from lift.platform.adapters import Mock
from lift.platform.auth import Forbidden
from lift.platform.store import Store


@pytest.fixture(scope="module")
def run():
    return S.demo_run()


def make(day=3):
    clock = [float(S.at(day, 6))]
    svc = S.Service(Store(clock=lambda: clock[0]), {k: Mock(k) for k in S.ENV})
    return svc, clock


def drain(svc, clock, minutes=3):
    for _ in range(minutes):
        svc.jobs.run_due()
        clock[0] += 60
    svc.jobs.run_due()


def test_each_day_synced_once_even_after_a_timeout(run):
    syncs = [j for j in run.jobs.list(limit=500) if j["kind"] == "export.sync"]
    keys = [j["idempotency_key"] for j in syncs]
    assert len(keys) == len(set(keys))
    assert [j["attempts"] for j in syncs if j["attempts"] > 1] == [2]
    assert all(j["status"] == "done" for j in run.jobs.list(limit=500))


def test_broken_split_alerts_and_restart_sets_the_bad_days_aside(run):
    a = run.s.get("alert", "srm:E-108:0")
    assert a["raised_at"] == "Mon 7 Dec 06:00" and a["p"] < 0.001 and a["_status"] == "resolved"
    x = run.s.get("exp", "E-108")
    assert x["_status"] == "running" and x["restarts"] == 1 and x["window_start"] == "2026-12-08" and x["set_aside"] == 6
    assert run.s.get("alert", "srm:E-108:1") is None  # the split holds after the fix
    assert all(r["date"] >= "2026-12-08" for r in run.window("E-108"))


def test_guardrail_stops_early_with_an_always_valid_test(run):
    a = run.s.get("alert", "guardrail:E-109")
    assert a["raised_at"] == "Wed 9 Dec 06:00" and a["day"] == 7 and a["seq_p"] < 0.05
    assert a["naive_first"] == 1  # a daily normal p-value would have cried wolf on day 1
    d = run.s.get("decision", "E-109")
    assert d["verdict"] == "dont_ship" and d["_status"] == "posted" and "refund" in d["memo"]["body"].lower()
    assert run.s.get("exp", "E-109")["stopped_by"] == "jonah"


def test_short_planned_duration_runs_on_until_the_sample(run):
    x = run.s.get("exp", "E-107")
    assert x["extended"]["day"] == 21 and x["extended"]["until_day"] == 26 and x["finished"] == "2026-12-21"
    d = run.s.get("decision", "E-107")
    assert d["verdict"] == "no_win" and d["days"] == 26
    assert d["held_back"] and "Still running" in d["problems"][0]  # the old draft no longer matches


def test_memo_posted_once_after_sign_off(run):
    posts = [c for c in run.adapters["Slack"].calls if c.get("client_msg_id")]
    assert [c["client_msg_id"] for c in posts] == ["memo-E-109-dont_ship", "memo-E-107-no_win", "memo-E-107-no_win"]  # one failed attempt, then one post
    assert run.s.get("decision", "E-107")["posted_at"] == "Tue 22 Dec 11:05"


def test_refusals_audited(run):
    refused = {(e["actor"], e["target"]) for e in run.audit.entries(limit=500) if e["action"] == "refused"}
    assert {("mei", "experiment.pause"), ("ana", "experiment.stop"), ("ana", "decision.sign"), ("jonah", "settings.edit")} <= refused
    assert run.audit.verify()["ok"]


def test_override_needs_a_reason_and_invalid_never_ships():
    svc, clock = make()
    svc.s.put("decision", "E-X", {"id": "E-X", "name": "x", "verdict": "invalid", "label": "Invalid", "memo": {"body": "b"}}, status="awaiting sign-off")
    with pytest.raises(ValueError):
        svc.sign("jonah", "E-X", "no_win", "too short")
    with pytest.raises(ValueError):
        svc.sign("jonah", "E-X", "ship", "We believe in it strongly enough to ship.")
    svc.sign("jonah", "E-X", "no_win", "We will rerun it next quarter with a fixed split.")
    assert svc.s.get("decision", "E-X")["override"] is True


def test_restart_needs_a_pause_first():
    svc, clock = make()
    with pytest.raises(ValueError):
        svc.restart("ana", "E-108", "fixed")


def test_sync_twice_is_one_job():
    svc, clock = make()
    a, b = svc.sync_all(), svc.sync_all()
    assert a == b


@pytest.mark.parametrize("user,fn,args", [
    ("mei", "pause", ("E-108", "x")), ("ana", "stop", ("E-109", "x")), ("jonah", "restart", ("E-108", "x")),
    ("mei", "submit", ("E-107",)), ("ana", "sign", ("E-107",)), ("ana", "error_action", (1, "retry")),
    ("jonah", "update_setting", ("srm_p", 0.01)), ("nobody", "sync_all", ()),
])
def test_roles(user, fn, args):
    svc, _ = make()
    with pytest.raises(Forbidden):
        getattr(svc, fn)(user, *args)


def test_api():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from lift.api import make_app
    from lift.platform.identity import TrustedHeader
    svc, clock = make()
    c = TestClient(make_app(svc, TrustedHeader()))
    assert c.get("/api/experiments", headers={"X-User": "nobody"}).status_code == 403
    assert {x["id"] for x in c.get("/api/experiments", headers={"X-User": "mei"}).json()} == {"E-107", "E-108", "E-109"}
    assert c.post("/api/sync", headers={"X-User": "ana"}).status_code == 202
    c.post("/api/worker/run", headers={"X-User": "ana"})
    assert c.get("/api/experiments/E-108/checks", headers={"X-User": "mei"}).json()[0]["date"] == "2026-12-02"
    assert c.post("/api/experiments/E-108/pause", json={"reason": "x"}, headers={"X-User": "mei"}).status_code == 403
    assert c.post("/api/experiments/E-108/pause", json={"reason": "split"}, headers={"X-User": "ana"}).json()["_status"] == "paused"
    assert c.post("/api/experiments/E-108/stop", json={"reason": "x"}, headers={"X-User": "ana"}).status_code == 403
    assert c.post("/api/experiments/E-999/stop", json={}, headers={"X-User": "jonah"}).status_code == 404
    assert c.post("/api/decisions/E-107/submit", headers={"X-User": "ana"}).status_code == 409
    assert c.get("/api/health").json() == {"ok": True}  # open to anyone, so it says nothing about the data
    assert c.get("/api/audit").status_code == 401
    assert c.get("/api/audit", headers={"X-User": "mei"}).json()["verify"]["ok"]


# ---------------------------------------------------------------- planned looks, the calendar, the year
def test_planned_looks_are_taken_on_their_days(run):
    looks = {c["day"]: c["look"] for c in run.checks("E-108") if c.get("look")}
    assert sorted(looks) == [7, 14] and not any(x["crossed"] for x in looks.values())  # counted from the restart
    assert [e["target"] for e in run.audit.entries(limit=500) if e["action"] == "look.taken"] == ["E-108", "E-108"]


def test_a_crossed_boundary_raises_one_alert(monkeypatch):
    from lift import analysis as A
    monkeypatch.setattr(A, "looks", lambda e, series, tot, need: {"done": [{"look": 1, "day": len(series), "z": 5.0, "bound": 4.2, "crossed": "up"}]} if e.get("looks") else None)
    svc, clock = make()
    svc.sync_all()
    drain(svc, clock)
    alerts = [a for a in svc.s.list("alert") if a["kind"] == "look"]
    assert len(alerts) == 1 and any("boundary at look 1" in str(c.get("text")) for c in svc.adapters["Slack"].calls)


def test_the_split_alert_names_the_segment(run):
    where = run.s.get("alert", "srm:E-108:0")["where"]
    assert (where["dim"], where["level"]) == ("Device", "Mobile")


def test_two_planners_cannot_erase_each_other():
    from lift.platform.store import Conflict
    svc, _ = make()
    p = svc.plan()
    mine = [t for t in p["tests"] if t["status"] == "planned"]
    saved = svc.save_plan("ana", [dict(mine[0], start="2027-01-05")] + mine[1:], p["version"])
    assert saved["version"] == p["version"] + 1
    with pytest.raises(Conflict):
        svc.save_plan("jonah", mine, p["version"])
    assert next(t for t in svc.plan()["tests"] if t["id"] == "P-01")["start"] == "2027-01-05"


@pytest.mark.parametrize("change", [
    {"id": "E-107"}, {"id": "<b>"}, {"name": "x"}, {"surface": "Moon"}, {"start": "soon"}, {"start": "9999-12-31"}, {"share": 0}, {"share": 200}, {"share": 50.5},
    {"share": True}, {"mde": 0}, {"mde": float("nan")}, {"arms": 1}, {"arms": 400}, {"baseline": 1}, {"value": "5"}, {"days": 1}, {"days": 9999},
])
def test_a_plan_with_bad_values_is_refused(change):
    svc, _ = make()
    p = svc.plan()
    mine = [t for t in p["tests"] if t["status"] == "planned"]
    with pytest.raises(ValueError):
        svc.save_plan("ana", [dict(mine[0], **change)] + mine[1:], p["version"])
    assert svc.plan()["version"] == p["version"]


def test_a_plan_cannot_fake_a_running_test():
    svc, _ = make()
    p = svc.plan()
    out = svc.save_plan("ana", [dict(t, status="running", extra="x") for t in p["tests"] if t["status"] == "planned"], p["version"])
    mine = [t for t in out["tests"] if t["id"].startswith("P-")]
    assert all(t["status"] == "planned" and "extra" not in t for t in mine)


def test_auto_plan_only_proposes():
    svc, _ = make()
    before = svc.plan()
    out = svc.auto_plan("ana")
    assert not [c for c in out["conflicts"] if c["kind"] != "wary"] and svc.plan() == before
    with pytest.raises(Forbidden):
        svc.auto_plan("mei")


def test_a_submission_can_be_withdrawn_until_signed(run):
    svc, _ = make()
    svc.s.put("decision", "E-X", {"id": "E-X", "name": "x", "verdict": "ship", "label": "Ship it", "memo": {"body": "b"}}, status="awaiting analyst")
    svc.submit("ana", "E-X")
    with pytest.raises(Forbidden):
        svc.withdraw("jonah", "E-X")
    svc.withdraw("ana", "E-X")
    with pytest.raises(ValueError):
        svc.sign("jonah", "E-X")
    svc.submit("ana", "E-X")
    svc.sign("jonah", "E-X")
    with pytest.raises(ValueError):
        svc.withdraw("ana", "E-X")


def test_new_routes():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from lift.api import make_app
    from lift.platform.identity import TrustedHeader
    svc, _ = make()
    c, ana, mei = TestClient(make_app(svc, TrustedHeader())), {"X-User": "ana"}, {"X-User": "mei"}
    for path in ("/api/plan", "/api/portfolio", "/api/overlaps", "/api/design?baseline=0.03&mde=0.1&looks=4", "/api/experiments/E-107/analysis"):
        assert c.get(path).status_code == 401 and c.get(path, headers=mei).status_code == 200, path
    p = c.get("/api/plan", headers=ana).json()
    mine = [t for t in p["tests"] if t["status"] == "planned"]
    assert c.put("/api/plan", json={"tests": mine, "version": p["version"]}, headers=mei).status_code == 403
    assert c.put("/api/plan", json={"tests": mine, "version": p["version"]}, headers=ana).status_code == 200
    assert c.put("/api/plan", json={"tests": mine, "version": p["version"]}, headers=ana).status_code == 409
    assert c.put("/api/plan", json={"tests": mine * 10, "version": 1}, headers=ana).status_code == 422
    assert not [x for x in c.post("/api/plan/auto", headers=ana).json()["conflicts"] if x["kind"] != "wary"]
    assert c.get("/api/portfolio?alpha=2", headers=ana).status_code == 422 and "truth" not in c.get("/api/portfolio", headers=ana).text
    assert c.get("/api/design?baseline=0.9&mde=0.5", headers=ana).status_code == 409
    assert c.get("/api/experiments/E-999/analysis", headers=ana).status_code == 404
