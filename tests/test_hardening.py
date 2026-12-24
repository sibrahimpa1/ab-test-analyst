"""One regression test per security or reliability problem found in review."""
import sqlite3
import threading

import pytest

from lift import analysis as A, live, memo as M, service as S, stats
from lift.data import EXPERIMENTS
from lift.platform.audit import Audit
from lift.platform.identity import Tokens, TrustedHeader, Unauthenticated, new_token
from lift.platform.jobs import Jobs
from lift.platform.store import Conflict, Store

from .test_service import drain, make


def exp(eid):
    return next(e for e in EXPERIMENTS if e["id"] == eid)


# ---------------------------------------------------------------- jobs and storage
def test_job_of_a_dead_worker_is_picked_up_again():
    t = [0.0]
    s = Store(clock=lambda: t[0])
    j = Jobs(s, Audit(s), lease=300)
    j.handler("k")(lambda p, job: "ok")
    i = j.enqueue("k", {})["id"]
    s.x("UPDATE jobs SET status='running', attempts=1, lease_until=300 WHERE id=?", (i,))  # claimed, then the worker died
    assert j.run_due() == []
    t[0] = 301
    assert j.run_due() == [{"id": i, "status": "done"}]


def test_a_job_that_keeps_killing_its_worker_is_parked():
    s = Store(clock=lambda: 1000.0)
    j = Jobs(s, Audit(s))
    i = j.enqueue("k", {}, max_attempts=2)["id"]
    s.x("UPDATE jobs SET status='running', attempts=2, lease_until=1 WHERE id=?", (i,))
    j.recover()
    assert j.get(i)["status"] == "dead"


def test_a_slow_worker_cannot_overwrite_the_one_that_took_over():
    s = Store(clock=lambda: 1000.0)
    j = Jobs(s, Audit(s))

    @j.handler("k")
    def slow(p, job):
        s.x("UPDATE jobs SET attempts=attempts+1 WHERE id=?", (job["id"],))  # someone else claimed it meanwhile
        return "stale"

    i = j.enqueue("k", {})["id"]
    assert j.run_due(limit=1)[0]["status"] == "superseded"
    assert j.get(i)["result"] is None


def test_two_workers_on_one_file_never_run_a_job_twice(tmp_path):
    ran, stores = [], [Store(str(tmp_path / "a.db")) for _ in range(2)]
    queues = [Jobs(s, Audit(s)) for s in stores]
    for q in queues:
        q.handler("k")(lambda p, job: ran.append(p["n"]))
    for n in range(40):
        queues[0].enqueue("k", {"n": n})
    ts = [threading.Thread(target=q.run_due) for q in queues]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(ran) == list(range(40))


def test_transaction_rolls_back_whole():
    s = Store()
    with pytest.raises(RuntimeError):
        with s.tx():
            s.put("a", "1", {})
            with s.tx():
                s.put("a", "2", {})
            raise RuntimeError
    assert s.list("a") == []


def test_databases_from_before_leases_are_upgraded(tmp_path):
    p = str(tmp_path / "old.db")
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, payload TEXT NOT NULL, idempotency_key TEXT UNIQUE, "
               "status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 4, run_after REAL NOT NULL, "
               "last_error TEXT, result TEXT, created_at REAL NOT NULL, finished_at REAL)")
    db.commit()
    db.close()
    s = Store(p)
    Jobs(s, Audit(s)).enqueue("k", {})
    assert Jobs(s, Audit(s)).run_due()[0]["status"] == "dead"  # runs, and has no handler


def test_long_histories_are_read_whole():
    """Rows were read through a 5,000 limit shared by all experiments: past it, new days silently vanished."""
    svc, _ = make()
    with svc.s.tx():
        for i in range(5200):
            svc.s.put("row", f"E-OLD:{i}:x", {"exp": "E-OLD", "date": "2025-01-01", "variant": "x"})
        svc.s.put("row", "E-107:2026-12-02:Control", {"exp": "E-107", "date": "2026-12-02", "variant": "Control"})
    assert len(svc.rows("E-107")) == 1 and len(svc.rows("E-OLD")) == 5200


# ---------------------------------------------------------------- the service
def test_days_missed_while_the_service_was_down_are_caught_up():
    svc, clock = make(3)
    svc.sync_all()
    drain(svc, clock)
    clock[0] = float(S.at(7, 6))
    svc.sync_all()
    drain(svc, clock)
    assert [c["date"] for c in svc.checks("E-107")] == ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06"]


def test_a_late_export_is_retried_not_skipped():
    svc, clock = make(3)
    late, svc.source["E-107"] = svc.source["E-107"], []
    svc.sync_all()
    drain(svc, clock)
    assert svc.checks("E-107") == []
    svc.source["E-107"] = late
    drain(svc, clock, minutes=8)
    assert [c["date"] for c in svc.checks("E-107")] == ["2026-12-02"]


def test_rerunning_an_analysis_keeps_a_decision_already_in_review():
    svc, clock = make(3)
    svc.sync_all()
    drain(svc, clock)
    svc.stop("jonah", "E-109", "Refunds.")
    drain(svc, clock)
    svc.submit("ana", "E-109")
    svc._analyse({"exp": "E-109", "reason": "stopped on a guardrail"})
    assert svc.s.get("decision", "E-109")["_status"] == "awaiting sign-off"


def test_a_platform_failure_changes_nothing():
    svc, _ = make()
    svc.adapters["GrowthBook"].fail_next(1, ConnectionError("down"))
    with pytest.raises(ConnectionError):
        svc.pause("ana", "E-108", "Split looks off.")
    assert svc.s.get("exp", "E-108")["_status"] == "running"


def test_stale_record_cannot_overwrite_a_newer_one():
    svc, _ = make()
    mine = svc.s.get("exp", "E-108")
    svc.pause("ana", "E-108", "Split looks off.")
    with pytest.raises(Conflict):
        svc._save("exp", mine, "running")


def test_sign_off_takes_only_real_decisions():
    svc, _ = make()
    svc.s.put("decision", "E-X", {"id": "E-X", "name": "x", "verdict": "ship", "label": "Ship it", "memo": {"body": "b"}}, status="awaiting sign-off")
    for bad in ("running", "banana"):
        with pytest.raises(ValueError):
            svc.sign("jonah", "E-X", bad, "Five words of plain reason here.")
    assert svc.s.get("decision", "E-X")["_status"] == "awaiting sign-off"


@pytest.mark.parametrize("key,bad", [("srm_p", "0.001"), ("srm_p", 0.9), ("sync_hour", 24), ("sync_hour", True), ("guardrail_tolerance", -1), ("channel", "<!channel>"), ("channel", 5)])
def test_settings_are_validated(key, bad):
    svc, _ = make()
    before = svc.s.setting(key)
    with pytest.raises(ValueError):
        svc.update_setting("rosa", key, bad)
    assert svc.s.setting(key) == before


def test_names_cannot_ping_or_link_in_slack():
    svc, clock = make()
    svc.s.put("decision", "E-X", {"id": "E-X", "name": "<!channel> <https://evil.example|sale>", "verdict": "ship", "label": "Ship it", "memo": {"body": "p < 0.001"}}, status="awaiting sign-off")
    svc.sign("jonah", "E-X")
    drain(svc, clock)
    text = next(c["text"] for c in svc.adapters["Slack"].calls if c.get("client_msg_id"))
    assert "<" not in text and "&lt;!channel&gt;" in text and "p &lt; 0.001" in text


# ---------------------------------------------------------------- statistics at the edges
def test_empty_and_tiny_samples_do_not_crash():
    assert stats.proportion(0, 0, 0, 0)["p"] == 1.0 and stats.means(0, 0, 0, 1, 5, 25)["p"] == 1.0 and stats.srm([0, 0], [1, 1])["p"] == 1.0


def test_tiny_p_values_do_not_round_to_zero():
    assert 0 < stats.chi2_sf(100, 1) < 1e-20 and stats.chi2_sf(100, 1) == pytest.approx(stats.two_sided(10), rel=1e-9)


# ---------------------------------------------------------------- memos
def test_memo_cannot_restate_a_p_value_or_flip_a_sign():
    a, e = A.analyse(exp("E-107")), exp("E-107")
    good = M.RECORDED["E-107"]
    assert M.check(good, a, e) == []
    assert M.check(dict(good, body=good["body"].replace("p = 0.069", "p = 0.04")), a, e) == ["p = 0.04 isn't in the analysis."]
    assert M.check(dict(good, body=good["body"].replace("+9.9%", "-9.9%")), a, e) == ["-9.9% isn't in the analysis."]


@pytest.mark.parametrize("e", EXPERIMENTS, ids=[e["id"] for e in EXPERIMENTS])
def test_the_code_written_memo_passes_its_own_checks(e):
    a = A.analyse(e)
    assert M.check(M.fallback(a, e), a, e) == []


def test_live_request_carries_no_planted_truth_and_a_cut_off_answer_is_refused():
    e = exp("E-105")
    sent = live.request(A.analyse(e), e)
    assert "truth" not in str(sent["messages"]) and "ana" not in str(sent["messages"]).split()
    with pytest.raises(RuntimeError):
        live.parse("max_tokens", '{"verdict": "ship"')
    with pytest.raises(RuntimeError):
        live.parse("end_turn", '{"verdict": "ship"}')


def test_a_model_outage_does_not_hold_up_a_decision(monkeypatch):
    svc, _ = make()
    monkeypatch.setenv("LIFT_LIVE", "1")
    monkeypatch.setattr(live, "write_memo", lambda a, e: (_ for _ in ()).throw(TimeoutError("down")))
    svc.sync_all()
    svc.jobs.run_due()
    svc._analyse({"exp": "E-109", "reason": "stopped on a guardrail"})
    assert svc.s.get("decision", "E-109")["memo"]["written_by"] == "code"


# ---------------------------------------------------------------- the API
def client(auth=None, **kw):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from lift.api import make_app
    svc, _ = make()
    return svc, TestClient(make_app(svc, auth or TrustedHeader()), **kw)


def test_tokens_decide_who_you_are():
    token, h = new_token()
    svc, c = client(Tokens({"ana": h}))
    assert c.get("/api/experiments").status_code == 401
    assert c.get("/api/experiments", headers={"X-User": "rosa"}).status_code == 401  # the header means nothing here
    assert c.get("/api/experiments", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/api/experiments", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert c.put("/api/settings/channel", json={"value": "#x"}, headers={"Authorization": f"Bearer {token}"}).status_code == 403


def test_the_service_refuses_to_start_without_a_way_to_sign_in():
    from lift.api import auth_from_env
    with pytest.raises(SystemExit):
        auth_from_env({})
    with pytest.raises(ValueError):
        Tokens.parse("ana=plaintext-token")
    with pytest.raises(Unauthenticated):
        TrustedHeader().user({})


@pytest.mark.parametrize("method,path", [("get", p) for p in ("experiments", "experiments/E-107/checks", "decisions", "alerts", "jobs", "errors", "audit", "logs", "integrations")] +
                         [("post", p) for p in ("experiments/E-107/pause", "decisions/E-107/submit", "decisions/E-107/sign", "sync", "worker/run", "errors/1/retry")])
def test_every_route_needs_a_caller(method, path):
    _, c = client()
    assert getattr(c, method)(f"/api/{path}").status_code == 401


def test_bad_bodies_are_refused():
    svc, c = client()
    h = {"X-User": "ana"}
    assert c.post("/api/experiments/E-108/pause", content=b"x" * 70000, headers=h).status_code == 413
    assert c.post("/api/experiments/E-108/pause", content=iter([b"x" * 40000] * 3), headers=h).status_code == 413  # no Content-Length
    assert c.post("/api/experiments/E-108/pause", json={"reason": {"$ne": 1}}, headers=h).status_code == 422
    assert c.post("/api/experiments/E-108/pause", json={"reason": " "}, headers=h).status_code == 409
    assert c.post("/api/worker/run", headers={"X-User": "mei"}).status_code == 403
    assert svc.s.get("exp", "E-108")["_status"] == "running"


def test_responses_carry_security_headers_and_hide_internals():
    svc, c = client(raise_server_exceptions=False)
    r = c.get("/api/health")
    assert "default-src 'none'" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"
    svc.adapters["GrowthBook"].fail_next(1, ConnectionError("https://user:pw@internal.example refused"))
    r = c.post("/api/experiments/E-108/pause", json={"reason": "split"}, headers={"X-User": "ana"})
    assert r.status_code == 502 and "internal.example" not in r.text


def test_the_worker_syncs_on_its_own_and_reports_ready():
    from lift.api import Worker, make_app
    from fastapi.testclient import TestClient
    svc, _ = make()
    w = Worker(svc, every=0.05)
    with TestClient(make_app(svc, TrustedHeader(), w)) as c:
        for _ in range(100):
            if svc.checks("E-107") and w.beat:
                break
            w.stopping.wait(0.05)
        assert c.get("/api/ready").status_code == 200
    assert not w.is_alive() and [x["date"] for x in svc.checks("E-107")] == ["2026-12-02"]
