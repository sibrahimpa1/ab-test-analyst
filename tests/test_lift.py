import json
import math

import pytest

from lift import analysis as A, evals, memo as M, stats as S
from lift.data import EXPERIMENTS
from lift.review import Board, ReviewError


def exp(eid):
    return next(e for e in EXPERIMENTS if e["id"] == eid)


def test_normal_quantiles_and_chi_square():
    assert abs(S.z_for(0.975) - 1.959964) < 1e-5 and abs(S.z_for(0.8) - 0.841621) < 1e-5
    assert abs(S.chi2_sf(3.841459, 1) - 0.05) < 1e-5 and abs(S.chi2_sf(5.991465, 2) - 0.05) < 1e-5
    assert abs(S.phi(1.96) - 0.975) < 1e-3


def test_proportion_test_matches_textbook():
    r = S.proportion(300, 10000, 345, 10000)
    assert abs(r["z"] - 1.8013) < 1e-3 and abs(r["p"] - 0.0717) < 1e-3
    assert r["ci"][0] < 0 < r["ci"][1]


def test_sample_size_and_power():
    n = S.sample_size(0.03, 0.10)
    assert 52000 < n < 54500
    assert abs(S.power_at(0.03, 0.10, n) - 0.8) < 0.01


def test_srm_flags_a_broken_split():
    assert S.srm([50000, 50000], [1, 1])["p"] > 0.5
    assert S.srm([50000, 52500], [1, 1])["p"] < 0.001


def test_holm_removes_lucky_wins():
    h = S.holm([0.014, 0.058, 0.3, 0.5, 0.8, 0.9])
    assert not any(h["significant"]) and h["adjusted"][0] == pytest.approx(0.084)


def test_peeking_safe_p_is_larger_than_naive_p():
    a = A.analyse(exp("E-103"))
    assert a["primary"]["res"]["p"] < 0.05 < a["series"][-1]["seq_p"]


@pytest.mark.parametrize("e", EXPERIMENTS, ids=[e["id"] for e in EXPERIMENTS])
def test_verdicts_match_the_planted_truth(e):
    assert A.analyse(e)["verdict"] == e["truth_verdict"]


def test_memo_number_and_verdict_checks():
    a, e = A.analyse(exp("E-101")), exp("E-101")
    good = dict(M.RECORDED["E-101"], body=M.RECORDED["E-101"]["body"].replace("+11.0%", "+9.0%"))
    assert M.check(good, a, e) == []
    assert any("isn't in the analysis" in p for p in M.check(M.RECORDED["E-101"], a, e))
    over = dict(good, body=good["body"] + " This proves the new copy is better.")
    assert any("Overclaims" in p for p in M.check(over, a, e))
    fb = M.fallback(a, e)
    assert M.check(fb, a, e) == []


def test_workflow():
    b = Board()
    with pytest.raises(ReviewError):
        b.publish("E-104", "ana")
    b.submit("E-104", "ana")
    with pytest.raises(ReviewError):
        b.sign_off("E-104", "jonah", "ship", "too short")
    b.sign_off("E-104", "jonah", "ship", "We ship it for the winter season and will measure retention separately.")
    b.publish("E-104", "ana")
    assert "differs from the analysis" in b.slack.posts[-1]["text"]


def test_evals_pass():
    r = evals.run()
    assert r["ok"], json.dumps(r, default=str)
