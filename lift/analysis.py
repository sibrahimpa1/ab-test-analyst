"""The analysis of one experiment: the checks that make a result trustworthy, the effect
with its interval, and a verdict decided by fixed rules. Claude never decides the verdict."""
from . import stats as S
from .data import EXPERIMENTS, EXPORTS, SETTINGS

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


def cumulative(e, rows):
    """Lift and p-value as they looked each day, and the always-valid p a peeking-safe test reports."""
    days = sorted({r["date"] for r in rows})
    c, t = e["variants"][0], e["variants"][1]
    series, diffs, vars_ = [], [], []
    for k in range(1, len(days) + 1):
        tot = totals(rows, e["variants"], k)
        pr = S.proportion(tot[c]["conversions"], tot[c]["users"], tot[t]["conversions"], tot[t]["users"], SETTINGS["alpha"])
        diffs.append(pr["diff"])
        vars_.append(pr["se"] ** 2)
        series.append({"day": k, "date": days[k - 1], "rel": pr["rel"], "lo": pr["rel_ci"][0], "hi": pr["rel_ci"][1], "p": pr["p"],
                       "seq_p": S.msprt_p(diffs, vars_, SETTINGS["tau2"])})
    return series


def analyse(e, rows=None, settings=SETTINGS):
    rows = rows if rows is not None else EXPORTS[e["id"]]
    v = e["variants"]
    tot = totals(rows, v)
    days = len({r["date"] for r in rows})
    checks = []
    # 1. sample ratio
    srm = S.srm([tot[x]["users"] for x in v], e["weights"])
    srm_ok = srm["p"] >= settings["srm_p"]
    checks.append({"id": "srm", "name": "Traffic split", "ok": srm_ok,
                   "text": ("Users split as planned" if srm_ok else "The split is off: " + " vs ".join(f"{tot[x]['users']:,}" for x in v) +
                            f" against a planned {':'.join(str(w) for w in e['weights'])}") + f" (χ² p = {srm['p']:.4f}).",
                   "detail": {"counts": [tot[x]["users"] for x in v], "expected": [round(x) for x in srm["expected"]], "p": srm["p"]}})
    # 2. sample size and duration
    need = S.sample_size(e["baseline"], e["mde"], settings["alpha"], settings["power"])
    have = min(tot[x]["users"] for x in v)
    full = have >= need and days >= 7
    power = S.power_at(e["baseline"], e["mde"], max(have, 1), settings["alpha"])
    checks.append({"id": "power", "name": "Sample size", "ok": full,
                   "text": f"{have:,} users per variant of the {need:,} needed to see a {e['mde'] * 100:.0f}% lift ({power * 100:.0f}% power)" + ("." if full else f"; {days} of {e['planned_days']} planned days."),
                   "detail": {"need": need, "have": have, "power": power, "days": days, "planned_days": e["planned_days"]}})
    # 3. comparisons: every variant against control, on the primary metric and revenue per visitor (Holm)
    comps = []
    for x in v[1:]:
        pr = S.proportion(tot[v[0]]["conversions"], tot[v[0]]["users"], tot[x]["conversions"], tot[x]["users"], settings["alpha"])
        rv = S.means(tot[v[0]]["users"], tot[v[0]]["revenue"], tot[v[0]]["revenue_sq"], tot[x]["users"], tot[x]["revenue"], tot[x]["revenue_sq"], settings["alpha"])
        comps.append({"variant": x, "metric": "Conversion rate", "res": pr})
        comps.append({"variant": x, "metric": "Revenue per visitor", "res": rv})
    holm = S.holm([c["res"]["p"] for c in comps], settings["alpha"])
    for c, adj, sig in zip(comps, holm["adjusted"], holm["significant"]):
        c["p_adj"], c["significant"] = adj, sig
    many = len(comps) > 2
    checks.append({"id": "multiple", "name": "Many comparisons", "ok": True,
                   "text": f"{len(comps)} comparisons; p-values adjusted with Holm so a lucky one can't pass as a win." if many else "One variant and two metrics; p-values adjusted with Holm."})
    # 4. peeking: stopped before the planned sample, and what a peeking-safe test says
    series = cumulative(e, rows) if len(v) == 2 else []
    stopped_early = e["status"] == "stopped" and not full
    seq_p = series[-1]["seq_p"] if series else None
    checks.append({"id": "peeking", "name": "Stopped on a peek", "ok": not stopped_early,
                   "text": (f"Stopped after {days} of {e['planned_days']} planned days while the daily p-value looked good. A test that allows peeking gives p = {seq_p:.2f}." if stopped_early and seq_p is not None
                            else "Ran to its planned sample." if e["status"] == "stopped" else "Still collecting; no decision yet.")})
    # 5. novelty: is the effect still there after the first week?
    nov = None
    if len(v) == 2 and days > settings["novelty_split_day"] + 7:
        early = totals([r for r in rows if r["date"] <= sorted({x["date"] for x in rows})[settings["novelty_split_day"] - 1]], v)
        late = totals([r for r in rows if r["date"] > sorted({x["date"] for x in rows})[settings["novelty_split_day"] - 1]], v)
        pe = S.proportion(early[v[0]]["conversions"], early[v[0]]["users"], early[v[1]]["conversions"], early[v[1]]["users"], settings["alpha"])
        pl = S.proportion(late[v[0]]["conversions"], late[v[0]]["users"], late[v[1]]["conversions"], late[v[1]]["users"], settings["alpha"])
        faded = pe["p"] < settings["alpha"] and pe["rel"] > 0 and pl["rel_ci"][0] <= 0
        nov = {"early": pe["rel"], "late": pl["rel"], "late_ci": pl["rel_ci"], "faded": faded}
        checks.append({"id": "novelty", "name": "Novelty effect", "ok": not faded,
                       "text": (f"Lift was {pe['rel'] * 100:+.1f}% in the first week but {pl['rel'] * 100:+.1f}% after it, and the later interval includes zero." if faded
                                else f"First week {pe['rel'] * 100:+.1f}%, after it {pl['rel'] * 100:+.1f}%: the effect holds.")})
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
    verdict, why = decide(e, srm_ok, full, stopped_early, comps, gbad, nov)
    primary = next(c for c in comps if c["metric"] == "Conversion rate")
    best = max((c for c in comps if c["metric"] == "Conversion rate"), key=lambda c: c["res"]["rel"])
    return {"id": e["id"], "verdict": verdict, "label": VERDICTS[verdict], "why": why, "checks": checks, "totals": tot, "comparisons": comps,
            "primary": primary, "best": best, "series": series, "novelty": nov, "guardrails": g, "days": days, "need": need, "have": have}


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


def analyse_all(settings=SETTINGS):
    return {e["id"]: analyse(e, settings=settings) for e in EXPERIMENTS}
