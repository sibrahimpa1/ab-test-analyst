"""The page as the service sends it, and the moments a live test passes through that a finished one never does."""
import pytest

from lift import page, service as S
from lift.platform.identity import Tokens, TrustedHeader, new_token

pytest.importorskip("fastapi")
pytest.importorskip("httpx")


def client(svc, auth=None, **kw):
    from fastapi.testclient import TestClient

    from lift.api import make_app
    return TestClient(make_app(svc, auth or TrustedHeader(), **kw))


@pytest.fixture()
def svc():
    return S.demo_run()


def shown(svc, eid):
    return next(i for i in page.payload(svc, "ana")["items"] if i["e"]["id"] == eid)


def test_the_shell_is_public_and_holds_no_data(svc):
    c = client(svc)
    r = c.get("/")
    assert r.status_code == 200 and "window.LIFT = null" in r.text and "E-101" not in r.text.split("window.LIFT")[0]
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp and "connect-src 'self'" in csp and "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert c.get("/api/page").status_code == 401


def test_the_page_gets_the_same_shape_live_and_static(svc):
    live = client(svc).get("/api/page", headers={"X-User": "ana"}).json()
    static = page.payload(svc)
    assert live.keys() == static.keys() and live["live"] and live["user"] == "ana" and not static["live"]
    assert [i["e"]["id"] for i in live["items"]] == [i["e"]["id"] for i in static["items"]]


def test_the_sign_in_mode_follows_the_server(svc):
    token, digest = new_token()
    assert client(svc, Tokens.parse(f"ana={digest}")).get("/api/signin").json() == {"mode": "token"}
    assert client(svc).get("/api/signin").json() == {"mode": "proxy"}
    assert client(svc, demo=True).get("/api/signin").json()["mode"] == "demo"
    assert client(svc, Tokens.parse(f"ana={digest}")).get("/api/page", headers={"Authorization": f"Bearer {token}"}).json()["user"] == "ana"


def test_another_site_cannot_act_through_your_browser(svc):
    c = client(svc)
    for site, code in (("cross-site", 403), ("same-site", 403), ("same-origin", 202)):
        assert c.post("/api/sync", headers={"X-User": "ana", "Sec-Fetch-Site": site}).status_code == code


def test_finished_tests_wait_for_a_decision_and_loading_twice_changes_nothing(svc):
    before = {d["id"]: d["_status"] for d in svc.s.list("decision", limit=None)}
    assert before["E-099"] == before["E-101"] == "posted" and before["E-105"] == "awaiting sign-off" and before["E-103"] == "awaiting analyst"
    svc.submit("ana", "E-103")
    svc.load_finished()
    assert svc.s.get("decision", "E-103")["_status"] == "awaiting sign-off"


def test_a_restarted_test_stays_on_the_page_before_its_first_new_day(svc):
    svc.pause("ana", "E-108", "Checking the cache rule")
    svc.restart("ana", "E-108", "Cache rule removed")
    a = shown(svc, "E-108")["a"]
    assert a["days"] == 0 and a["verdict"] == "running" and a["need"] > 0
    assert client(svc).get("/api/experiments/E-108/analysis", headers={"X-User": "ana"}).status_code == 200


def test_a_test_stopped_with_no_users_still_gets_a_decision(svc):
    svc.pause("ana", "E-108", "Checking the cache rule")
    svc.restart("ana", "E-108", "Cache rule removed")
    svc.stop("jonah", "E-108", "Not worth the traffic")
    svc.jobs.run_due()
    d = svc.s.get("decision", "E-108")
    assert d["_status"] == "awaiting analyst" and d["verdict"] == "keep_running" and "%" not in d["memo"]["body"]


def test_a_stop_on_the_refund_alert_is_not_called_a_peek(svc):
    it = shown(svc, "E-109")
    peek = next(c for c in it["a"]["checks"] if c["id"] == "peeking")
    assert peek["ok"] and "refund alert" in peek["text"]
    assert "7 of 21 planned days" in it["memo"]["use"]["body"]


def test_the_demo_service_runs_on_the_demo_data(monkeypatch):
    from lift import api
    monkeypatch.setenv("LIFT_DEMO", "1")
    monkeypatch.setenv("LIFT_TRUST_HEADER", "1")
    monkeypatch.delenv("LIFT_TOKENS", raising=False)
    from fastapi.testclient import TestClient
    x = TestClient(api._service()).get("/api/page", headers={"X-User": "mei"}).json()
    assert x["today"] == "2026-12-22" and len(x["items"]) == 11


def test_sample_memos_never_pass_as_model_output(svc, monkeypatch):
    from lift import analysis as A, live, memo as M
    from lift.data import EXPERIMENTS
    for i in page.payload(svc)["items"]:
        m = i["memo"]
        assert not m or (m["use"]["written_by"] in ("sample", "code") and (not m["draft"] or m["draft"]["written_by"] == "sample"))
    assert live.parse("end_turn", '{"verdict": "ship", "headline": "h", "body": "b"}')["written_by"] == "model"
    e = next(x for x in EXPERIMENTS if x["id"] == "E-100")
    assert M.review(A.analyse(e), e)["use"]["written_by"] == "sample"
    assert M.review(A.analyse(e), e, samples=False)["use"]["written_by"] == "code"  # live, and the model gave nothing
