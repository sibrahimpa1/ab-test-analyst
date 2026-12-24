"""The planner, the portfolio and the calendar compute in the browser. Same inputs, same answers as Python."""
import itertools
import json
import random
import shutil
import subprocess

import pytest

from lift import data as D, portfolio, schedule, sequential, stats as S
from pathlib import Path

TODAY = "2026-12-22"


def random_plans(n=30):
    rnd, out = random.Random(4), []
    for _ in range(n):
        plan = [D._test(f"P-{i:02d}", "x", rnd.choice(list(D.TRAFFIC)[:4]), schedule.iso(schedule.day("2026-12-15") + rnd.randrange(80)), rnd.randint(1, 5),
                        share=rnd.choice([20, 50, 100]), mde=rnd.choice([0.06, 0.08, 0.1, 0.15]), arms=rnd.choice([2, 2, 3])) for i in range(rnd.randint(1, 9))]
        if rnd.random() < 0.5:
            plan[0]["pinned"] = True
        plan.append(dict(plan[0], id="E-900", status="running", days=21, start="2026-12-10", pinned=False))
        out.append(plan)
    return out


CASES = {
    "planner": [[b, m, a, pw, n, q, z] for (b, m, a, pw), n, q, z in zip(
        itertools.product((0.01, 0.032, 0.08, 0.2), (0.02, 0.05, 0.1, 0.3), (0.01, 0.05, 0.1), (0.8, 0.9)),
        itertools.cycle((1000, 25000, 80000, 400000)), itertools.cycle((0.001, 0.02, 0.5, 0.9, 0.975, 0.999)), itertools.cycle((-3.2, -1, 0, 0.7, 1.96, 4.1)))],
    "designs": [[k, a, p] for k in (1, 2, 3, 5) for a in (0.05, 0.01) for p in (0.8, 0.9)],
    "programs": [[D.ARCHIVE, a] for a in (0.01, 0.05, 0.2)] + [[D.ARCHIVE[:3], 0.05]],
    "plans": [D.PLAN] + random_plans(), "traffic": D.TRAFFIC, "freezes": D.FREEZES, "wary": D.WARY, "today": TODAY,
}


@pytest.fixture(scope="module")
def js(tmp_path_factory):
    if not shutil.which("node"):
        pytest.skip("needs node")
    tmp = tmp_path_factory.mktemp("parity")
    (tmp / "c.json").write_text(json.dumps(CASES))
    run = subprocess.run(["node", str(Path(__file__).parent / "parity.js"), str(tmp / "c.json"), str(tmp / "o.json")], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return json.loads((tmp / "o.json").read_text())


def same(a, b, tol=1e-9):
    if isinstance(a, dict):
        assert a.keys() == b.keys()
        for k in a:
            same(a[k], b[k], tol)
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b)
        for x, y in zip(a, b):
            same(x, y, tol)
    elif isinstance(a, float):
        assert abs(a - b) < tol, (a, b)
    else:
        assert a == b


def test_planner_matches_python(js):
    for c, (n, pw, z, ph) in zip(CASES["planner"], js["planner"]):
        assert n == S.sample_size(c[0], c[1], c[2], c[3]), c
        assert abs(pw - S.power_at(c[0], c[1], c[4], c[2])) < 1e-9
        assert abs(z - S.z_for(c[5])) < 1e-9 and abs(ph - S.phi(c[6])) < 1e-12


def test_planned_looks_match_python(js):
    for c, got in zip(CASES["designs"], js["designs"]):
        same(sequential.design(*c), got, 1e-7)


def test_portfolio_matches_python(js):
    for c, got in zip(CASES["programs"], js["programs"]):
        same(portfolio.program(*c), got, 1e-8)


def test_calendar_matches_python(js):
    for plan, got in zip(CASES["plans"], js["plans"]):
        auto = schedule.autoplan(plan, D.TRAFFIC, D.FREEZES, TODAY)
        same(schedule.conflicts(plan, D.TRAFFIC, D.FREEZES, TODAY, D.WARY), got["before"])
        same(schedule.conflicts(auto, D.TRAFFIC, D.FREEZES, TODAY, D.WARY), got["after"])
        assert [t["start"] for t in auto] == got["starts"] and [schedule.length(t, D.TRAFFIC) for t in plan] == got["days"]
