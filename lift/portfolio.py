"""What did a year of testing really add up to? Tests that won were partly lucky, so their measured
lifts are too high (the winner's curse). Each lift is pulled toward what tests here usually do, by an
empirical Bayes prior fitted to every test that was run, winners and losers. A holdout group that never
got the changes checks the total. web/engine.js holds the same code for the page."""
import math

from .stats import phi, proportion, z_for


def prior(tests):
    """Mean and spread of true effects (Paule-Mandel): the spread left after sampling noise is taken out."""
    y, v = [t["rel"] for t in tests], [t["se"] ** 2 for t in tests]

    def fit(tau2):
        w = [1 / (x + tau2) for x in v]
        m = sum(a * b for a, b in zip(w, y)) / sum(w)
        return m, sum(a * (b - m) ** 2 for a, b in zip(w, y))
    lo, hi = 0.0, 0.25 if fit(0.0)[1] > len(y) - 1 else 0.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if fit(mid)[1] > len(y) - 1:
            lo = mid
        else:
            hi = mid
    tau2 = (lo + hi) / 2
    return {"mean": fit(tau2)[0], "tau": math.sqrt(tau2)}


def expect(rel, se, pr):
    """The lift to plan with: what the test measured, weighed against what tests here usually do."""
    k = pr["tau"] ** 2 / (pr["tau"] ** 2 + se ** 2)
    m, sd = pr["mean"] + k * (rel - pr["mean"]), math.sqrt(k) * se
    return {"rel": m, "sd": sd, "keep": k, "not_better": phi(-m / sd) if sd else float(m <= 0)}


def program(tests, alpha=0.05):
    """The shipped changes compounded: as claimed, and as expected. Ship rule: better, with p under alpha."""
    pr = prior(tests)
    zc, rows, claimed, logm, logv = z_for(1 - alpha / 2), [], 1.0, 0.0, 0.0
    for t in tests:
        x = expect(t["rel"], t["se"], pr)
        ship = t["rel"] / t["se"] > zc
        if ship:
            claimed *= 1 + t["rel"]
            logm += math.log(1 + x["rel"])
            logv += (x["sd"] / (1 + x["rel"])) ** 2
        rows.append(dict(t, shipped=ship, expected=x["rel"], sd=x["sd"], not_better=x["not_better"], claimed_total=claimed - 1, expected_total=math.exp(logm) - 1))
    s = 1.959964 * math.sqrt(logv)
    won = [r for r in rows if r["shipped"]]
    return {"prior": pr, "tests": rows, "shipped": len(won), "claimed": claimed - 1, "expected": math.exp(logm) - 1,
            "expected_ci": [math.exp(logm - s) - 1, math.exp(logm + s) - 1], "likely_duds": sum(r["not_better"] for r in won)}


def holdout(quarters, alpha=0.05):
    """Everyone else against the group that never got the shipped changes, quarter by quarter."""
    return [dict(quarter=q["quarter"], ends=q["ends"], users=q["holdout"][0], res=proportion(q["holdout"][1], q["holdout"][0], q["shipped"][1], q["shipped"][0], alpha)) for q in quarters]


def agree(claim, res):
    """Is a claimed total inside the holdout's interval?"""
    return res["rel_ci"][0] <= claim <= res["rel_ci"][1]
