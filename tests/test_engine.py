"""The engine against published values, brute force and simulation, never against itself."""
import itertools
import math
import random
import time

import pytest

from lift import analysis as A, data as D, overlap, portfolio, schedule, segments, sequential, stats as S
from lift.data import EXPERIMENTS

EXP = {e["id"]: e for e in EXPERIMENTS}


# ---------------------------------------------------------------- planned looks
def test_boundaries_match_the_published_tables():
    """Lan-DeMets O'Brien-Fleming-type, two-sided 0.05 (Jennison and Turnbull; also ldbounds)."""
    assert [round(b, 3) for b in sequential.bounds([0.25, 0.5, 0.75, 1])] == pytest.approx([4.333, 2.963, 2.359, 2.014], abs=2e-3)
    assert [round(b, 3) for b in sequential.bounds([0.2, 0.4, 0.6, 0.8, 1])] == pytest.approx([4.877, 3.357, 2.680, 2.290, 2.031], abs=2e-3)
    assert sequential.bounds([1.0])[0] == pytest.approx(1.959964, abs=1e-5)


def test_four_looks_keep_false_wins_at_five_in_a_hundred():
    rnd, times = random.Random(1), [0.25, 0.5, 0.75, 1.0]
    cs, n = sequential.bounds(times), 40000
    planned = every_look = 0
    for _ in range(n):
        b, a1, a2 = 0.0, False, False
        for t, c in zip(times, cs):
            b += rnd.gauss(0, 0.5)
            z = abs(b) / math.sqrt(t)
            a1, a2 = a1 or z > c, a2 or z > 1.96
        planned, every_look = planned + a1, every_look + a2
    assert abs(planned / n - 0.05) < 0.005
    assert every_look / n > 0.11  # what looking four times at a plain p-value does


def test_design_reaches_its_power():
    d = sequential.design(4)
    drift = (S.z_for(0.975) + S.z_for(0.8)) * math.sqrt(d["inflation"])
    assert d["inflation"] == pytest.approx(1.02, abs=0.005) and d["average"] < 0.9
    rnd, won, n = random.Random(2), 0, 20000
    for _ in range(n):
        b = 0.0
        for t, c in zip(d["times"], d["bounds"]):
            b += rnd.gauss(drift * 0.25, 0.5)
            if b / math.sqrt(t) > c:
                won += 1
                break
    assert abs(won / n - 0.8) < 0.012


def test_a_planned_early_stop_ships_and_a_peek_does_not():
    planned, peek = A.analyse(EXP["E-099"]), A.analyse(EXP["E-103"])
    assert planned["verdict"] == "ship" and planned["have"] < planned["need"] and planned["looks"]["crossed"]["look"] == 2
    assert peek["primary"]["res"]["p"] < 0.05 and peek["verdict"] == "keep_running"


def test_below_the_boundary_a_small_p_is_not_a_win():
    e = dict(EXP["E-101"], looks=[7, 14, 21, 28])
    rows = [r for r in D.EXPORTS["E-101"] if r["date"] <= "2026-11-01"]
    a = A.analyse(dict(e, days=7), rows)
    assert a["primary"]["res"]["p"] < 0.05 and a["looks"]["crossed"] is None and a["verdict"] == "keep_running"


# ---------------------------------------------------------------- variance reduction
def person_level(n=4000, seed=3, lift=0.2):
    rnd, groups = random.Random(seed), []
    for g in range(2):
        rows = []
        for _ in range(n):
            x = rnd.gauss(2, 1)
            rows.append((x, x * 0.8 + rnd.gauss(0, 0.6) + g * lift))
        groups.append(rows)
    return groups


def sums(rows):
    return {"n": len(rows), "x": sum(x for x, _ in rows), "xx": sum(x * x for x, _ in rows), "y": sum(y for _, y in rows),
            "yy": sum(y * y for _, y in rows), "xy": sum(x * y for x, y in rows)}


def test_cuped_from_sums_equals_cuped_on_people():
    c, t = person_level()
    r = S.cuped(sums(c), sums(t))
    # the same estimate from individual rows: adjust each person, then compare means
    every = c + t
    mx = sum(x for x, _ in every) / len(every)
    within = []
    for g in (c, t):
        gx, gy = sum(x for x, _ in g) / len(g), sum(y for _, y in g) / len(g)
        within += [(x - gx, y - gy) for x, y in g]
    theta = sum(x * y for x, y in within) / sum(x * x for x, _ in within)
    adj = [[y - theta * (x - mx) for x, y in g] for g in (c, t)]
    means = [sum(a) / len(a) for a in adj]
    se = math.sqrt(sum(sum((v - m) ** 2 for v in a) / len(a) ** 2 for a, m in zip(adj, means)))
    assert r["diff"] == pytest.approx(means[1] - means[0], abs=1e-9) and r["se"] == pytest.approx(se, rel=1e-9)
    assert r["reduction"] == pytest.approx(0.64, abs=0.03)  # correlation 0.8 squared


def test_cuped_stays_unbiased():
    got = [S.cuped(*map(sums, person_level(300, seed)))["diff"] for seed in range(200)]
    m = sum(got) / len(got)
    assert abs(m - 0.2) < 3 * math.sqrt(sum((g - m) ** 2 for g in got)) / len(got)


def test_cuped_tightens_every_clean_test():
    for e in EXPERIMENTS:
        cu = A.analyse(e)["primary"]["cuped"]
        if e.get("ramp"):
            assert cu is None
        else:
            assert 0.1 < cu["reduction"] < 0.3


# ---------------------------------------------------------------- traffic mix
def test_simpsons_paradox_is_caught():
    """The kidney-stone numbers: worse in every stratum, better in total."""
    strata = []
    for (cn, ck), (tn, tk) in (((87, 81), (270, 234)), ((263, 192), (80, 55))):
        pc, pt = ck / cn, tk / tn
        strata.append((cn, pc, pc * (1 - pc), tn, pt, pt * (1 - pt)))
    assert S.proportion(273, 350, 289, 350)["diff"] > 0 > S.stratified(strata)["diff"]


def test_a_ramp_that_flips_the_total():
    a = A.analyse(EXP["E-100"])
    assert a["mix"]["pooled"]["rel"] > 0.1 and a["mix"]["pooled"]["p"] < 0.001  # the dashboard's number
    assert a["primary"]["res"]["rel"] < 0 and a["primary"]["res"]["p"] < 0.05 and a["verdict"] == "dont_ship"
    assert a["checks"][0]["ok"]  # the split followed its plan day by day, so it isn't reported as broken


def test_groups_that_differed_before_the_test_make_it_invalid():
    rows = [dict(r, pre=round(r["pre"] * (1.05 if r["variant"] != "Control" else 1))) for r in D.EXPORTS["E-101"]]
    a = A.analyse(EXP["E-101"], rows)
    assert a["verdict"] == "invalid" and a["checks"][0]["ok"]


# ---------------------------------------------------------------- segments and overlaps
def test_segments_add_up_to_the_total():
    for e in EXPERIMENTS:
        for r in D.EXPORTS[e["id"]]:
            for dim in r["seg"].values():
                assert [sum(x) for x in zip(*dim.values())] == [r["users"], r["conversions"]]


def test_only_the_planted_segment_is_reported():
    out = {e["id"]: A.analyse(e)["segments"] for e in EXPERIMENTS}
    assert [(i, g["dim"]) for i, s in out.items() for g in s["groups"] if g["differs"]] == [("E-101", "Device")]
    assert out["E-106"]["lucky"] >= 2 and out["E-106"]["found"] == 0  # 24 looks at a test with no effect
    assert out["E-102"]["split_source"]["level"] in ("Desktop", "New")


def test_shrinking_moves_toward_the_mean_and_never_past_it():
    for g in A.analyse(EXP["E-101"])["segments"]["groups"]:
        for lv in g["levels"]:
            assert min(lv["res"]["rel"], g["mean"]) - 1e-9 <= lv["shrunk"] <= max(lv["res"]["rel"], g["mean"]) + 1e-9


def test_interaction_needs_the_effects_not_to_add_up():
    add = [[[50000, 1500], [50000, 1700]], [[50000, 1700], [50000, 1900]]]
    clash = [[[50000, 1500], [50000, 1700]], [[50000, 1700], [50000, 1500]]]
    assert overlap.interaction(add)["p"] > 0.8 and overlap.interaction(clash)["p"] < 1e-5
    # for a two by two table the test is the squared z of the difference in differences
    se = math.sqrt(sum(k / n * (1 - k / n) / n for r in clash for n, k in r))
    d = (clash[1][1][1] - clash[1][0][1] - clash[0][1][1] + clash[0][0][1]) / 50000
    assert overlap.interaction(clash)["q"] == pytest.approx((d / se) ** 2, rel=1e-6)


def test_only_the_planted_interaction_is_found():
    assert [(x["a"], x["b"]) for x in overlap.analyse(EXPERIMENTS, D.overlaps()) if x["found"]] == [("E-101", "E-105")]


# ---------------------------------------------------------------- the year
def test_expected_lifts_beat_measured_ones():
    """Many simulated years: the shipped tests' claimed total is too high, the expected one is not."""
    rnd, claimed, expected = random.Random(8), [], []
    for _ in range(300):
        tests = []
        for _ in range(24):
            true, se = rnd.gauss(0.01, 0.03), rnd.uniform(0.02, 0.03)
            tests.append({"rel": rnd.gauss(true, se), "se": se, "truth": true})
        p = portfolio.program(tests)
        truth = math.prod(1 + t["truth"] for t in p["tests"] if t["shipped"]) - 1
        claimed.append(p["claimed"] - truth)
        expected.append(p["expected"] - truth)
    assert sum(claimed) / 300 > 0.05 and abs(sum(expected) / 300) < 0.015


def test_the_holdout_sides_with_the_expected_total():
    p = portfolio.program(D.ARCHIVE)
    h = portfolio.holdout(D.holdout_quarters([t["id"] for t in p["tests"] if t["shipped"]]))[-1]["res"]
    assert not portfolio.agree(p["claimed"], h) and portfolio.agree(p["expected"], h)


# ---------------------------------------------------------------- the calendar
def busy(tests):
    """Every rule checked day by day, without the engine's own overlap code."""
    for t in tests:
        a, b = schedule.day(t["start"]), schedule.day(t["start"]) + schedule.length(t, D.TRAFFIC)
        for f in D.FREEZES:
            for n in (a, b):
                if t["status"] == "planned" and schedule.day(f["from"]) <= n <= schedule.day(f["to"]):
                    return False
        for n in range(a, b):
            if sum(u["share"] for u in tests if u["surface"] == t["surface"] and schedule.day(u["start"]) <= n < schedule.day(u["start"]) + schedule.length(u, D.TRAFFIC)) > 100:
                return False
    return True


def test_the_draft_plan_has_each_kind_of_conflict():
    kinds = {c["kind"] for c in schedule.conflicts(D.PLAN, D.TRAFFIC, D.FREEZES, "2026-12-22", D.WARY)}
    assert kinds == {"traffic", "freeze", "wary"} and not busy(D.PLAN)
    late = [dict(D.PLAN[0], start="2026-12-01"), dict(D.PLAN[1], share=30)]
    assert {"past", "long"} <= {c["kind"] for c in schedule.conflicts(late, D.TRAFFIC, D.FREEZES, "2026-12-22")}


def test_auto_plan_breaks_no_rule_and_leaves_pinned_tests():
    from .test_parity import random_plans
    for plan in [D.PLAN] + random_plans(40):
        plan = [t for t in plan if not t.get("pinned") and t["status"] == "planned"]
        assert busy(schedule.autoplan(plan, D.TRAFFIC, D.FREEZES, "2026-12-22"))
    pinned = [dict(D.PLAN[1], pinned=True)] + D.PLAN[2:]
    assert schedule.autoplan(pinned, D.TRAFFIC, D.FREEZES, "2026-12-22")[0]["start"] == D.PLAN[1]["start"]


def test_auto_plan_is_as_good_as_trying_every_order():
    plan = [t for t in D.PLAN if t["surface"] in ("Product page", "Checkout", "Cart")]
    first, best = schedule.day("2026-12-22") + 1, 0
    for surface in {t["surface"] for t in plan}:
        here = [t for t in plan if t["surface"] == surface]
        best += min(schedule._place(o, [], D.TRAFFIC, D.FREEZES, first)[1] for o in itertools.permutations(here))
    got = schedule.autoplan(plan, D.TRAFFIC, D.FREEZES, "2026-12-22")
    cost = sum(t["value"] * (schedule.day(t["start"]) + schedule.length(t, D.TRAFFIC) - first) for t in got)
    assert cost == best


def test_the_earliest_day_is_the_one_a_day_by_day_search_finds():
    from .test_parity import random_plans
    first = schedule.day("2026-12-22") + 1
    for plan in random_plans(40):
        t, others = plan[0], plan[1:]
        others = [u for u in others if u["surface"] == t["surface"]]
        placed = [(u["share"], schedule.day(u["start"]), schedule.day(u["start"]) + schedule.length(u, D.TRAFFIC)) for u in others]
        n, a = schedule.length(t, D.TRAFFIC), first
        while schedule._frozen(a, D.FREEZES) or schedule._frozen(a + n, D.FREEZES) or any(sum(s for s, b, e in placed if b <= p < e) + t["share"] > 100 for p in range(a, a + n)):
            a += 1
        assert schedule._earliest(t, placed, D.TRAFFIC, D.FREEZES, first) == a


def test_a_full_plan_on_one_surface_is_planned_quickly():
    plan = [D._test(f"P-{i:02d}", "x", "Cart", "2027-01-04", 1 + i % 5, share=10 + 10 * (i % 5)) for i in range(60)]
    t0 = time.perf_counter()
    out = schedule.autoplan(plan, D.TRAFFIC, D.FREEZES, "2026-12-22")
    assert time.perf_counter() - t0 < 10 and busy(out)
