"""The analysis of one experiment: the checks that make a result trustworthy, the effect
with its interval, and a verdict decided by fixed rules. Claude never decides the verdict."""
import datetime as dt

from . import segments, sequential, stats as S
from .data import EXPERIMENTS, EXPORTS, SETTINGS, weights_on

VERDICTS = {
    "ship": "Ship it", "dont_ship": "Don't ship", "no_win": "No winner", "keep_running": "Keep running",
    "invalid": "Invalid: don't read the result", "running": "Still running",
}


def totals(rows, variants, upto=None):
    out = {v: {"users": 0, "conversions": 0, "revenue": 0.0, "revenue_sq": 0.0, "refunds": 0, "add_to_cart": 0} for v in variants}
    days = sorted({r["date"] for r in rows})
    keep = set(days[:upto]) if upto else set(days)
    for r in rows:
        if r["date"] in keep:
            for k in out[r["variant"]]:
                out[r["variant"]][k] += r[k]
    return out


def expected_split(e, rows):
    """Users each variant should have had, day by day: a ramp changes the plan while the test runs."""
    out, days = [0.0] * len(e["variants"]), sorted({r["date"] for r in rows})
    first = min([e["start"], *days]) if e.get("ramp") else None
    for d in days:
        n = sum(r["users"] for r in rows if r["date"] == d)
        w = weights_on(e, _gap(first, d)) if first else e["weights"]
        out = [a + n * x / sum(w) for a, x in zip(out, w)]
    return out


def _gap(a, b):
    return (dt.date(*map(int, b.split("-"))) - dt.date(*map(int, a.split("-")))).days


def by_day(e, rows, x, metric, upto=None):
    """Variant x against control inside each day, then combined: safe when the split or season moved."""
    days = sorted({r["date"] for r in rows})[:upto]
    at = {(r["date"], r["variant"]): r for r in rows}
    strata = []
    for d in days:
        s = []
        for v in (e["variants"][0], x):
            r = at.get((d, v))
            n = r["users"] if r else 0
            if metric == "conversions":
                m = r["conversions"] / n if n else 0.0
                var = m * (1 - m)
            else:
                m = r["revenue"] / n if n else 0.0
                var = max(0.0, r["revenue_sq"] / n - m * m) if n else 0.0
            s += [n, m, var]
        strata.append(tuple(s))
    return S.stratified(strata, SETTINGS["alpha"])


def cuped(rows, control, x, metric, alpha):
    """The comparison with the noise that visits before the test explain taken out."""
    if not rows or "pre" not in rows[0]:
        return None
    g = {}
    for v in (control, x):
        mine = [r for r in rows if r["variant"] == v]
        t = {k: sum(r[k] for r in mine) for k in ("users", "conversions", "revenue", "revenue_sq", "pre", "pre_sq", "pre_conv", "pre_rev")}
        y = ("conversions", "conversions", "pre_conv") if metric == "conversions" else ("revenue", "revenue_sq", "pre_rev")
        g[v] = {"n": t["users"], "y": t[y[0]], "yy": t[y[1]], "x": t["pre"], "xx": t["pre_sq"], "xy": t[y[2]]}
    return S.cuped(g[control], g[x], alpha)


def balance(rows, control, x):
    """Visits before the test can't depend on the variant. If they differ, the groups differ."""
    m = []
    for v in (control, x):
        mine = [r for r in rows if r["variant"] == v]
        n, s, q = (sum(r[k] for r in mine) for k in ("users", "pre", "pre_sq"))
        mean = s / n if n else 0.0
        m.append((mean, max(0.0, q / n - mean * mean) / n if n else 0.0))
    return dict(S.effect(m[0][0], m[1][0], m[0][1], m[1][1]), variant=x)


def looks(e, series, tot, need):
    """The planned looks reached so far, each with its boundary, and what is left to gain by running on."""
    if not e.get("looks") or not series:
        return None
    v, alpha = e["variants"], SETTINGS["alpha"]
    full = need * sequential.design(len(e["looks"]), alpha, SETTINGS["power"])["inflation"]
    out, times = [], []
    for k, d in enumerate(e["looks"]):
        if d > len(series):
            break
        t = min(1.0, series[d - 1]["have"] / full)
        if times and t <= times[-1]:
            break
        times.append(t)
        out.append({"look": k + 1, "day": d, "date": series[d - 1]["date"], "t": t, "z": series[d - 1]["z"], "rel": series[d - 1]["rel"]})
    for row, c in zip(out, sequential.bounds(times, alpha)):
        row["bound"] = c
        row["crossed"] = "up" if row["z"] >= c else "down" if row["z"] <= -c else None
    done = next((r for r in out if r["crossed"]), None)
    now = min(1.0, min(tot[x]["users"] for x in v) / full)
    ahead = times + [x for x in [i / len(e["looks"]) for i in range(1, len(e["looks"]) + 1)] if x > (times[-1] if times else 0) + 0.02]
    if ahead[-1] < 1:
        ahead.append(1.0)
    cs = sequential.bounds(ahead, alpha)
    drift = S.z_for(1 - alpha / 2) + S.z_for(SETTINGS["power"])
    return {"done": out, "crossed": done, "full": round(full), "t": now, "next": next((d for d in e["looks"] if d > len(series)), None), "planned": len(e["looks"]),
            "ahead": [{"t": t, "bound": c} for t, c in zip(ahead, cs)], "chance": sequential.conditional_power(series[-1]["z"], now, cs[-1], drift)}


def cumulative(e, rows):
    """Lift and p-value as they looked each day, and the always-valid p a peeking-safe test reports."""
    days = sorted({r["date"] for r in rows})
    c, t = e["variants"][0], e["variants"][1]
    series, diffs, vars_ = [], [], []
    for k in range(1, len(days) + 1):
        tot = totals(rows, e["variants"], k)
        pr = S.proportion(tot[c]["conversions"], tot[c]["users"], tot[t]["conversions"], tot[t]["users"], SETTINGS["alpha"])
        if e.get("ramp"):
            pr = by_day(e, rows, t, "conversions", k)
        diffs.append(pr["diff"])
        vars_.append(pr["se"] ** 2)
        series.append({"day": k, "date": days[k - 1], "rel": pr["rel"], "lo": pr["rel_ci"][0], "hi": pr["rel_ci"][1], "p": pr["p"], "z": pr["z"], "have": min(tot[c]["users"], tot[t]["users"]),
                       "seq_p": S.msprt_p(diffs, vars_, SETTINGS["tau2"])})
    return series


def analyse(e, rows=None, settings=SETTINGS):
    rows = rows if rows is not None else EXPORTS[e["id"]]
    v = e["variants"]
    tot = totals(rows, v)
    days = len({r["date"] for r in rows})
    checks = []
    # 1. sample ratio
    srm = S.srm([tot[x]["users"] for x in v], expected_split(e, rows))
    srm_ok = srm["p"] >= settings["srm_p"]
    checks.append({"id": "srm", "name": "Traffic split", "ok": srm_ok,
                   "text": ("Users split as planned" if srm_ok else "The split is off: " + " vs ".join(f"{tot[x]['users']:,}" for x in v) +
                            " against a planned " + " vs ".join(f"{round(x):,}" for x in srm["expected"])) + f" (χ² p = {srm['p']:.4f}).",
                   "detail": {"counts": [tot[x]["users"] for x in v], "expected": [round(x) for x in srm["expected"]], "p": srm["p"]}})
    # 2. sample size and duration
    need = S.sample_size(e["baseline"], e["mde"], settings["alpha"], settings["power"])
    have = min(tot[x]["users"] for x in v)
    full = have >= need and days >= 7
    series = cumulative(e, rows) if len(v) == 2 else []
    plan = looks(e, series, tot, need)
    crossed = plan["crossed"] if plan else None
    power = S.power_at(e["baseline"], e["mde"], max(have, 1), settings["alpha"])
    checks.append({"id": "power", "name": "Sample size", "ok": full or bool(crossed),
                   "text": f"Stopped at planned look {crossed['look']} of {plan['planned']}: z = {crossed['z']:.2f} is past the boundary of {crossed['bound']:.2f}." if crossed and not full else f"{have:,} users per variant of the {need:,} needed to see a {e['mde'] * 100:.0f}% lift ({power * 100:.0f}% power)" + ("." if full else f"; {days} of {e['planned_days']} planned days."),
                   "detail": {"need": need, "have": have, "power": power, "days": days, "planned_days": e["planned_days"]}})
    # 3. comparisons: every variant against control, on the primary metric and revenue per visitor (Holm)
    comps = []
    for x in v[1:]:
        pr = by_day(e, rows, x, "conversions") if e.get("ramp") else S.proportion(tot[v[0]]["conversions"], tot[v[0]]["users"], tot[x]["conversions"], tot[x]["users"], settings["alpha"])
        rv = by_day(e, rows, x, "revenue") if e.get("ramp") else S.means(tot[v[0]]["users"], tot[v[0]]["revenue"], tot[v[0]]["revenue_sq"], tot[x]["users"], tot[x]["revenue"], tot[x]["revenue_sq"], settings["alpha"])
        comps.append({"variant": x, "metric": "Conversion rate", "res": pr, "cuped": None if e.get("ramp") else cuped(rows, v[0], x, "conversions", settings["alpha"])})
        comps.append({"variant": x, "metric": "Revenue per visitor", "res": rv, "cuped": None if e.get("ramp") else cuped(rows, v[0], x, "revenue", settings["alpha"])})
    holm = S.holm([c["res"]["p"] for c in comps], settings["alpha"])
    for c, adj, sig in zip(comps, holm["adjusted"], holm["significant"]):
        c["p_adj"], c["significant"] = adj, sig
    if plan:  # a test with planned looks is decided by its boundary, not by a plain p-value
        last = plan["done"][-1] if plan["done"] else None
        comps[0]["significant"] = bool(crossed) or bool(full and last and abs(comps[0]["res"]["z"]) >= plan["ahead"][-1]["bound"])
    many = len(comps) > 2
    checks.append({"id": "multiple", "name": "Many comparisons", "ok": True,
                   "text": f"{len(comps)} comparisons; p-values adjusted with Holm so a lucky one can't pass as a win." if many else "One variant and two metrics; p-values adjusted with Holm."})
    # 4. peeking: stopped before the planned sample, and what a peeking-safe test says
    stopped_early = e["status"] == "stopped" and not full and not crossed
    seq_p = series[-1]["seq_p"] if series else None
    checks.append({"id": "peeking", "name": "Stopped on a peek", "ok": not stopped_early,
                   "text": (f"Stopped after {days} of {e['planned_days']} planned days " + ("while the daily p-value looked good" if series[-1]["p"] < settings["alpha"] else "without enough users") + f". A test that allows peeking gives p = {seq_p:.2f}." if stopped_early and seq_p is not None
                            else "Stopped on a planned look, past its boundary." if crossed and not full else "Ran to its planned sample." if e["status"] == "stopped" else "Still collecting; no decision yet.")})
    # 5. novelty: is the effect still there after the first week?
    nov = None
    if len(v) == 2 and days > settings["novelty_split_day"] + 7:
        early = totals([r for r in rows if r["date"] <= sorted({x["date"] for x in rows})[settings["novelty_split_day"] - 1]], v)
        late = totals([r for r in rows if r["date"] > sorted({x["date"] for x in rows})[settings["novelty_split_day"] - 1]], v)
        pe = S.proportion(early[v[0]]["conversions"], early[v[0]]["users"], early[v[1]]["conversions"], early[v[1]]["users"], settings["alpha"])
        pl = S.proportion(late[v[0]]["conversions"], late[v[0]]["users"], late[v[1]]["conversions"], late[v[1]]["users"], settings["alpha"])
        if e.get("ramp"):
            first = sorted({x["date"] for x in rows})[settings["novelty_split_day"] - 1]
            pe, pl = by_day(e, [r for r in rows if r["date"] <= first], v[1], "conversions"), by_day(e, [r for r in rows if r["date"] > first], v[1], "conversions")
        faded = pe["p"] < settings["alpha"] and pe["rel"] > 0 and pl["rel_ci"][0] <= 0
        nov = {"early": pe["rel"], "late": pl["rel"], "late_ci": pl["rel_ci"], "faded": faded}
        checks.append({"id": "novelty", "name": "Novelty effect", "ok": not faded,
                       "text": (f"Lift was {pe['rel'] * 100:+.1f}% in the first week but {pl['rel'] * 100:+.1f}% after it, and the later interval includes zero." if faded
                                else f"First week {pe['rel'] * 100:+.1f}%, after it {pl['rel'] * 100:+.1f}%.")})
    # 6. guardrail: refund rate may not get worse by more than the tolerance
    g = []
    for x in v[1:]:
        rc = tot[v[0]]["refunds"] / max(1, tot[v[0]]["conversions"])
        rt = tot[x]["refunds"] / max(1, tot[x]["conversions"])
        pr = S.proportion(tot[v[0]]["refunds"], max(1, tot[v[0]]["conversions"]), tot[x]["refunds"], max(1, tot[x]["conversions"]), settings["alpha"])
        harmed = pr["rel_ci"][0] > 0 and pr["rel"] > settings["guardrail_tolerance"]
        g.append({"variant": x, "control": rc, "treatment": rt, "rel": pr["rel"], "rel_ci": pr["rel_ci"], "harmed": harmed})
    gbad = [x for x in g if x["harmed"]]
    checks.append({"id": "guardrail", "name": "Guardrail: refund rate", "ok": not gbad,
                   "text": ("Refund rate rose " + ", ".join(f"{x['rel'] * 100:+.0f}% for {x['variant']}" for x in gbad) + f", past the {settings['guardrail_tolerance'] * 100:.0f}% tolerance." if gbad
                            else "Refund rate not significantly worse: " + ", ".join(f"{x['rel'] * 100:+.0f}% for {x['variant']} (interval {x['rel_ci'][0] * 100:+.0f}% to {x['rel_ci'][1] * 100:+.0f}%)" for x in g) + ".")})
    # 7. the groups were alike before the test
    even = [balance(rows, v[0], x) for x in v[1:]] if rows and "pre" in rows[0] else []
    skew = [b for b in even if b["p"] < settings["srm_p"]]
    if even:
        b = min(even, key=lambda b: b["p"])
        checks.append({"id": "balance", "name": "Groups alike before the test", "ok": not skew, "detail": {"p": b["p"], "control": b["control"], "treatment": b["treatment"]},
                       "text": f"Visits in the 28 days before: {b['control']:.2f} in control, {b['treatment']:.2f} in {b['variant']} (p {'< 0.001' if b['p'] < 0.001 else '= %.3f' % b['p']})."})
    # 8. the traffic mix: pooled totals against the same days compared
    mix = None
    if len(v) == 2:
        pooled = S.proportion(tot[v[0]]["conversions"], tot[v[0]]["users"], tot[v[1]]["conversions"], tot[v[1]]["users"], settings["alpha"])
        same = by_day(e, rows, v[1], "conversions")
        moved = abs(pooled["diff"] - same["diff"]) > max(pooled["se"], same["se"])
        mix = {"pooled": pooled, "same": same, "moved": moved, "ramp": e.get("ramp")}
        checks.append({"id": "mix", "name": "Traffic mix", "ok": not moved,
                       "text": (f"Totals say {pooled['rel'] * 100:+.1f}%, the same days compared say {same['rel'] * 100:+.1f}%. The split changed during the test, so days are compared like for like." if moved
                                else "Totals and day-by-day comparison agree.")})
    where = segments.analyse(e, rows, settings, expected_split(e, rows))
    done = bool(crossed) or (full and (e["status"] == "stopped" or days >= e["planned_days"]))  # enough users early is still a peek
    verdict, why = decide(e, srm_ok and not skew, done, stopped_early, comps, gbad, nov)
    primary = next(c for c in comps if c["metric"] == "Conversion rate")
    best = max((c for c in comps if c["metric"] == "Conversion rate"), key=lambda c: c["res"]["rel"])
    return {"id": e["id"], "verdict": verdict, "label": VERDICTS[verdict], "why": why, "checks": checks, "totals": tot, "comparisons": comps,
            "primary": primary, "best": best, "series": series, "novelty": nov, "guardrails": g, "days": days, "need": need, "have": have,
            "looks": plan, "segments": where, "mix": mix}


def decide(e, srm_ok, full, stopped_early, comps, gbad, nov):
    if not srm_ok:
        return "invalid", "The traffic split is broken, so any difference may come from who saw each variant, not from the change."
    if e["status"] == "running" and not full:
        return "running", "Still collecting users; the result isn't readable yet."
    if stopped_early:
        return "keep_running", "Stopped before it had enough users. Early wins on small samples are usually noise; restart and run to the planned sample."
    if gbad:
        return "dont_ship", "The change hurts a guardrail metric more than the tolerance allows."
    wins = [c for c in comps if c["significant"] and c["res"]["diff"] > 0 and c["metric"] == "Conversion rate"]
    losses = [c for c in comps if c["significant"] and c["res"]["diff"] < 0 and c["metric"] == "Conversion rate"]
    if losses and not wins:
        return "dont_ship", "The variant lowers conversion."
    if nov and nov["faded"]:
        return "dont_ship", "The lift came from novelty in the first week and didn't last."
    if not wins:
        return "no_win", "No variant beats control once the comparisons are adjusted for how many were made."
    return "ship", f"{wins[0]['variant']} lifts conversion, and every check passes."


def unread(e, settings=SETTINGS):
    """A test with no days yet, as after a restart: the same shape as analyse(), with nothing measured."""
    need = S.sample_size(e["baseline"], e["mde"], settings["alpha"], settings["power"])
    zero = {"variant": e["variants"][1], "metric": "Conversion rate", "cuped": None, "res": {"rel": 0.0, "rel_ci": [0.0, 0.0], "p": 1.0}}
    verdict = "keep_running" if e["status"] == "stopped" else "running"
    return {"verdict": verdict, "label": VERDICTS[verdict], "why": "Stopped before any users arrived." if e["status"] == "stopped" else "No users yet.", "days": 0, "have": 0, "need": need, "series": [], "comparisons": [],
            "primary": zero, "best": zero, "guardrails": [], "novelty": None, "looks": None, "segments": None, "mix": None,
            "checks": [{"id": "power", "name": "Sample size", "ok": False, "text": f"0 users per variant of the {need:,} needed.", "detail": {"need": need, "have": 0}}]}


def analyse_all(settings=SETTINGS):
    return {e["id"]: analyse(e, settings=settings) for e in EXPERIMENTS}
