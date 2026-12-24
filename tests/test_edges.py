"""What an impatient person, a slow platform or a second restart does to the service and the page."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from lift import analysis as A, data as D, memo as M, page, service as S
from lift.platform.store import Store
from lift.sitebuild import render, tidy

ROOT = Path(__file__).resolve().parent.parent
E101 = next(e for e in D.EXPERIMENTS if e["id"] == "E-101")


def clocked(ts=S.T0):
    clock = [float(ts)]
    svc = S.Service(Store(clock=lambda: clock[0]))
    svc.jobs.s.clock = svc.s.clock = lambda: clock[0]
    return svc, clock


def morning(svc, clock, d):
    clock[0] = S.at(d, 6)
    svc.sync_all()
    svc.jobs.run_due()


def play(*steps, answers=None, page=ROOT / "site" / "index.html"):
    if not shutil.which("node"):
        pytest.skip("needs node")
    run = subprocess.run(["node", str(ROOT / "tests" / "act.js"), str(page)], input=json.dumps({"steps": steps, "answers": answers or {}}), capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


# ---------------------------------------------------------------- restarts and catching up
def test_refunds_that_rise_again_after_a_restart_raise_a_new_alert():
    svc, clock = clocked()
    for d in range(3, 10):
        morning(svc, clock, d)
    first = [a for a in svc.s.list("alert", limit=None) if a["exp"] == "E-109" and a["kind"] == "guardrail"]
    assert len(first) == 1 and first[0]["_status"] == "open"
    svc.pause("ana", "E-109", "Refunds are up")
    svc.restart("ana", "E-109", "Bundle terms rewritten")
    assert not [a for a in svc.s.list("alert", status="open", limit=None) if a["exp"] == "E-109"], "the days behind it were set aside"
    for d in range(10, 23):
        morning(svc, clock, d)
    assert len([a for a in svc.s.list("alert", status="open", limit=None) if a["exp"] == "E-109" and a["kind"] == "guardrail"]) == 1


def test_restarting_after_a_pause_over_midnight_asks_for_no_day_before_the_restart():
    svc, clock = clocked()
    for d in range(3, 8):
        morning(svc, clock, d)
    svc.pause("ana", "E-108", "Split looks off")
    clock[0] = S.at(11, 9)
    svc.restart("ana", "E-108", "Cache rule removed")
    svc.sync_all()  # the worker asks every few seconds
    svc.jobs.run_due()
    assert "2026-12-10" not in {c["date"] for c in svc.checks("E-108")}


def test_the_first_start_reads_every_day_since_the_test_began():
    svc, clock = clocked(S.at(6, 6))
    svc.sync_all()
    svc.jobs.run_due()
    assert {r["date"] for r in svc.window("E-108")} == {"2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"}


def test_an_export_that_lands_after_the_stop_does_not_change_the_result_under_the_memo():
    svc, clock = clocked()
    for d in range(3, 9):
        morning(svc, clock, d)
    clock[0] = S.at(9, 6)
    svc.adapters["GrowthBook"].fail_next(3, TimeoutError("read timed out"))
    svc.sync_all()
    svc.jobs.run_due()
    svc.stop("jonah", "E-109", "Refunds are up")
    svc.jobs.run_due()
    days = svc.s.get("decision", "E-109")["days"]
    clock[0] += 3600
    svc.jobs.run_due()
    assert svc.analysis("E-109", "stopped")[1]["days"] == days


def test_a_late_day_keeps_its_place_in_the_checks():
    svc, clock = clocked()
    morning(svc, clock, 3)
    clock[0] = S.at(6, 6)
    svc.adapters["GrowthBook"].fail_next(1, TimeoutError("read timed out"))
    svc.sync_all()
    svc.jobs.run_due()
    clock[0] += 3600
    svc.jobs.run_due()
    seen = svc.checks("E-107")
    assert len(seen) == 4 and [c["day"] for c in seen] == sorted(c["day"] for c in seen)
    assert [sum(c["users"]) for c in seen] == sorted(sum(c["users"]) for c in seen)


def test_a_test_still_short_after_its_extension_is_extended_again(monkeypatch):
    svc, clock = clocked()
    x = svc.s.get("exp", "E-108")
    svc._save("exp", dict(x, planned_days=2, extended={"at": "", "day": 2, "have": 1, "need": 2, "until_day": 3}), "running")
    for d in range(3, 8):
        morning(svc, clock, d)
    x = svc.s.get("exp", "E-108")
    assert x["_status"] == "running" and x["extended"]["until_day"] > len({r["date"] for r in svc.window("E-108")})


def test_a_restart_forgets_the_old_extension():
    svc, clock = clocked()
    x = svc.s.get("exp", "E-108")
    svc._save("exp", dict(x, extended={"at": "", "day": 21, "have": 1, "need": 2, "until_day": 40}), "running")
    svc.pause("ana", "E-108", "Broken")
    svc.restart("ana", "E-108", "Fixed")
    assert not svc.s.get("exp", "E-108").get("extended")
    assert next(t for t in svc.running_tests() if t["id"] == "E-108")["days"] == 21


# ---------------------------------------------------------------- the verdict and the memo
def test_enough_users_before_the_planned_days_is_still_running():
    e = dict(S.LIVE[0], id="E-900", traffic=60000, days=8, planned_days=28, truth={"lift": [0.0, 0.12]}, looks=None)
    D.SEEDS["E-900"] = 5
    a = A.analyse(e, D.generate(e))
    assert a["have"] >= a["need"] and a["days"] == 8
    assert a["verdict"] == "running"


@pytest.mark.parametrize("claim", ["+28.0%", "28%", "28 percent"])
def test_a_count_cannot_be_passed_off_as_a_lift(claim):
    a = A.analyse(E101)  # 28 days, a lift of +9.0%
    memo = {"verdict": a["verdict"], "headline": "Ship it", "body": f"The new wording lifted conversion by {claim}."}
    assert M.check(memo, a, E101)


def test_a_clear_effect_in_a_very_large_test_is_read_not_a_crash():
    """The always-valid p overflowed: 4% against 6% with five million users per variant stopped the sync."""
    from lift import stats
    one = stats.proportion(200_000, 5_000_000, 300_000, 5_000_000)
    assert stats.msprt_p([one["diff"]], [one["se"] ** 2], 1e-4) < 1e-12


def test_changing_the_tolerance_later_does_not_clear_a_decided_test():
    svc, clock = clocked()
    for r in svc.source["E-109"]:  # refunds up by about half
        r["refunds"] = int(r["refunds"] * 0.8) if r["variant"] == "Bundle" else r["refunds"]
    for d in range(3, 20):
        morning(svc, clock, d)
    svc.stop("jonah", "E-109", "Refunds are up")
    svc.jobs.run_due()
    assert svc.s.get("decision", "E-109")["verdict"] == "dont_ship"
    svc.update_setting("rosa", "guardrail_tolerance", 1.0)
    it = next(i for i in page.payload(svc)["items"] if i["e"]["id"] == "E-109")
    guard = next(c for c in it["a"]["checks"] if c["id"] == "guardrail")
    assert it["a"]["verdict"] == "dont_ship" and not guard["ok"]


# ---------------------------------------------------------------- the API and the admin views
def client(svc):
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from lift.api import make_app
    from lift.platform.identity import TrustedHeader
    return TestClient(make_app(svc, TrustedHeader()), raise_server_exceptions=False)


def test_the_analysis_of_a_finished_or_unknown_test_is_an_answer_not_a_crash():
    c, h = client(S.demo_run()), {"X-User": "ana"}
    r = c.get("/api/experiments/E-101/analysis", headers=h)
    assert r.status_code == 200 and r.json()["verdict"] == "ship"
    assert c.get("/api/experiments/E-999/analysis", headers=h).status_code == 404
    assert c.get("/api/experiments/E-999/checks", headers=h).status_code == 404


def test_only_a_failed_job_can_be_retried_and_only_real_retries_are_logged():
    svc = S.demo_run()
    c, h = client(svc), {"X-User": "rosa"}
    done = svc.jobs.list("done", limit=1)[0]["id"]
    before = len(svc.audit.entries(limit=1000))
    assert c.post("/api/errors/99999/retry", headers=h).status_code == 404
    assert c.post(f"/api/errors/{done}/retry", headers=h).status_code == 409
    assert c.post(f"/api/errors/{done}/drop", headers=h).status_code == 409
    assert len(svc.audit.entries(limit=1000)) == before


def test_an_old_failed_job_stays_in_the_admin_view():
    svc = S.demo_run()
    j = svc.jobs.enqueue("nobody.handles.this", {})
    svc.jobs.run_due()
    for i in range(600):
        svc.jobs.enqueue("notify", {"text": "x"}, delay=1e6)
    out = page.jobs(svc)
    assert j["id"] in [f["id"] for f in out["failures"]]
    assert next(k for k in out["kinds"] if k["kind"] == "notify")["waiting"] == 600


# ---------------------------------------------------------------- the page
def test_undo_takes_back_the_test_it_was_offered_for():
    out = play(["go", "#exp/E-103"], ["click", "submit"], ["go", "#exp/E-105"], ["click", "undo-submit"])
    assert out["items"]["E-103"]["decision"] == "awaiting analyst"
    assert out["items"]["E-105"]["decision"] == "awaiting sign-off"


@pytest.mark.parametrize("route", ["#constructor", "#admin/constructor", "#exp/E-101/toString", "#admin/__proto__"])
def test_a_made_up_address_opens_a_real_view(route):
    view = play(["go", route])["views"][-1]
    assert len(view) > 400 and "[object" not in view


def test_a_typed_reason_survives_a_redraw():
    view = play(["go", "#exp/E-108"], ["type", {"in": "note", "note": "pause"}, "Checking the cache"], ["go", "#calendar"], ["go", "#exp/E-108"])["views"][-1]
    assert "Checking the cache" in view


def test_a_test_stopped_in_the_demo_fails_the_same_checks_as_on_the_service():
    svc = S.demo_run()
    svc.stop("jonah", "E-108", "Not worth the traffic")
    svc.jobs.run_due()
    live = {c["id"]: c["ok"] for c in next(i for i in page.payload(svc)["items"] if i["e"]["id"] == "E-108")["a"]["checks"]}
    demo = play(["user", "jonah"], ["go", "#exp/E-108"], ["submit", "stop", "E-108", {"reason": "Not worth the traffic"}])["items"]["E-108"]
    assert demo["exp"] == "stopped" and dict(demo["checks"]) == live


def service_page(tmp_path):
    f = tmp_path / "page.html"
    f.write_text(render()[0])
    return f


def test_a_button_someone_else_already_pressed_goes_away(tmp_path):
    """Two tabs, or two people: the second click is refused, and the page then shows what is true."""
    svc = S.demo_run()
    before = tidy(page.payload(svc, "ana"))
    eid = "E-103"
    svc.submit("ana", eid)
    after = tidy(page.payload(svc, "ana"))
    out = play(["go", "#exp/" + eid], ["click", "submit"], page=service_page(tmp_path), answers={
        "GET /api/signin": [{"status": 200, "body": {"mode": "token"}}], "GET /api/page": [{"status": 200, "body": before}, {"status": 200, "body": after}],
        f"POST /api/decisions/{eid}/submit": [{"status": 409, "body": {"detail": "nothing to submit"}}]})
    assert 'data-act="submit"' in out["views"][0] and 'data-act="submit"' not in out["views"][1]


def test_signing_out_right_after_signing_still_signs(tmp_path):
    data = tidy(page.payload(S.demo_run(), "jonah"))
    out = play(["go", "#exp/E-105"], ["submit", "sign", "E-105", {"decision": "dont_ship", "reason": ""}], ["click", "signout"], page=service_page(tmp_path), answers={
        "GET /api/signin": [{"status": 200, "body": {"mode": "token"}}], "GET /api/page": [{"status": 200, "body": data}],
        "POST /api/decisions/E-105/sign": [{"status": 200, "body": {}}]})
    assert ["POST /api/decisions/E-105/sign", "Bearer a-token"] in [a[:2] for a in out["asked"]]
