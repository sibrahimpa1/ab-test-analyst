"""Checks a decision memo before anyone reads it: the verdict must be the one the rules
reached, every number must come from the analysis, the memo must name what drove the
verdict, and it may not overclaim. A memo that fails is held back and a plain memo
written by code is used instead."""
import json
import re
from pathlib import Path

from .analysis import VERDICTS

# written for the demo, not by a model; they go through the same checks as a live draft
SAMPLES = {k: dict(v, written_by="sample") for k, v in json.loads((Path(__file__).parent / "sample_memos.json").read_text()).items() if k != "_about"}
NUM = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?")
PERCENT = re.compile(r"\s*(?:%|per ?cent\b)", re.I)
OVERCLAIM = re.compile(r"\b(proves?|proven|guarantee[sd]?|definitely|certain(?:ly)?|no doubt)\b", re.I)
MUST = {  # verdict -> words the memo must use, and why
    "invalid": (r"split", "say that the traffic split is broken"),
    "keep_running": (r"planned|sample|enough users", "say it stopped before the planned sample"),
    "running": (r"planned|enough|too early", "say it is still too early"),
}


def allowed(a, e):
    """Every value a memo may state, signed and unrounded: all of them, those that are percentages, and p-values. "28%"
    is wrong when 28 is the number of days, and p-values are kept apart: a memo that
    turns p = 0.069 into p = 0.04 is wrong even though 0.04 looks like some other number here."""
    nums, share, ps = [], [], [a["checks"][0]["detail"]["p"]]
    for c in a["comparisons"]:
        r = c["res"]
        share += [r["rel"] * 100] + [x * 100 for x in r.get("rel_ci", [])]
        if c["metric"] == "Conversion rate":
            share += [r["control"] * 100, r["treatment"] * 100]
        else:
            nums += [r["control"], r["treatment"]]
        ps += [r["p"], c["p_adj"]]
    for g in a["guardrails"]:
        share += [g["rel"] * 100, g["control"] * 100, g["treatment"] * 100] + [x * 100 for x in g["rel_ci"]]
    if a["novelty"]:
        share += [a["novelty"]["early"] * 100, a["novelty"]["late"] * 100] + [x * 100 for x in a["novelty"]["late_ci"]]
    if a["series"]:
        ps.append(a["series"][-1]["seq_p"])
    if a.get("mix"):
        share += [a["mix"][k]["rel"] * 100 for k in ("pooled", "same")]
        ps += [a["mix"][k]["p"] for k in ("pooled", "same")]
    nums += [round(x) for x in a["checks"][0]["detail"]["expected"]]
    for c in a["checks"]:
        if c["id"] == "balance":
            nums += [c["detail"]["control"], c["detail"]["treatment"], 28]
            ps.append(c["detail"]["p"])
    if a.get("looks"):
        done = a["looks"]["done"]
        nums += [x[k] for x in done for k in ("z", "bound", "look", "day")] + [a["looks"]["planned"]]
        share += [x["rel"] * 100 for x in done]
    nums += [a["have"], a["need"], a["days"], e["planned_days"], len(a["comparisons"])]
    nums += [a["totals"][v]["users"] for v in e["variants"]]
    share += [a["checks"][1]["detail"]["power"] * 100, e["mde"] * 100] + [100 * w / sum(e["weights"]) for w in e["weights"]]
    return nums + share, share, ps


def _says(token, value):
    """Does the written number state this value at the precision it was written with?"""
    n, digits = float(token.replace(",", "")), len(token.partition(".")[2])
    v = value if token[0] in "+-" else abs(value)
    return abs(n - v) <= 0.5 * 10 ** -digits + 1e-9


P_VALUE = re.compile(r"\bp\s*(=|<|>|≈)\s*(\d*\.?\d+)", re.I)


def check(memo, a, e):
    problems = []
    if memo["verdict"] != a["verdict"]:
        problems.append(f"Says “{VERDICTS.get(memo['verdict'], memo['verdict'])}”, but the analysis says “{a['label']}”: {a['why']}")
    nums, share, ps = allowed(a, e)
    text = (memo["headline"] + " " + memo["body"]).replace("\u2212", "-")
    for m in P_VALUE.finditer(text):
        op, n = m.group(1), float(m.group(2))
        if not any(p < n if op == "<" else p > n if op == ">" else _says(m.group(2), p) for p in ps):
            problems.append(f"p {op} {m.group(2)} isn't in the analysis.")
    names = sorted([e["name"], e["id"], *e["variants"]], key=len, reverse=True)
    rest = P_VALUE.sub(" ", text)
    for x in names:  # a number in a name ("Hero 2") is not a claim
        rest = rest.replace(x, " ")
    for m in NUM.finditer(rest):
        percent = PERCENT.match(rest, m.end())
        if not any(_says(m.group(0), x) for x in (share if percent else nums)):
            problems.append(f"{m.group(0)}{'%' if percent else ''} isn't in the analysis.")
    if a["verdict"] in MUST and not re.search(MUST[a["verdict"]][0], text, re.I):
        problems.append(f"Doesn't {MUST[a['verdict']][1]}.")
    if any(not c["ok"] and c["id"] == "guardrail" for c in a["checks"]) and not re.search(r"refund", text, re.I):
        problems.append("Doesn't mention the refund rate, the guardrail that decided this.")
    if a["novelty"] and a["novelty"]["faded"] and not re.search(r"first week|novelty", text, re.I):
        problems.append("Doesn't mention that the lift faded after the first week.")
    if a.get("mix") and a["mix"]["moved"] and not re.search(r"day by day|same days|split changed", text, re.I):
        problems.append("Doesn't mention that the split changed, which is why the totals mislead.")
    if OVERCLAIM.search(text):
        problems.append(f"Overclaims: “{OVERCLAIM.search(text).group(0)}”.")
    return problems


def _p(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def fallback(a, e):
    """A plain memo written by code from the analysis: always correct, never pretty."""
    if not a["days"]:
        return {"verdict": a["verdict"], "headline": a["label"] + ": " + e["name"], "body": f"{e['name']}. {a['why']}", "written_by": "code"}
    p = a["best"]
    r = p["res"]
    fails = [c["text"] for c in a["checks"] if not c["ok"]]
    body = (f"{e['name']}. {a['why']} {p['variant']} vs control on conversion: {r['rel'] * 100:+.1f}% "
            f"(interval {r['rel_ci'][0] * 100:+.1f}% to {r['rel_ci'][1] * 100:+.1f}%, {_p(r['p'])}, adjusted {_p(p['p_adj'])}). ")
    if fails:
        body += "What decided it: " + " ".join(fails)
    return {"verdict": a["verdict"], "headline": a["label"] + ": " + e["name"], "body": body.strip(), "written_by": "code"}


def review(a, e, draft=None, samples=True):
    """samples=False in live mode: a missing draft becomes the memo written by code, never a sample."""
    draft = (draft or (SAMPLES.get(e["id"]) if samples else None)) if a["days"] else None  # nothing measured, nothing to write about
    problems = check(draft, a, e) if draft else ["No draft."]
    return {"draft": draft, "problems": problems, "use": draft if not problems else fallback(a, e), "held_back": bool(problems)}
