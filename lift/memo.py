"""Checks a decision memo before anyone reads it: the verdict must be the one the rules
reached, every number must come from the analysis, the memo must name what drove the
verdict, and it may not overclaim. A memo that fails is held back and a plain memo
written by code is used instead."""
import json
import re
from pathlib import Path

from .analysis import VERDICTS

RECORDED = json.loads((Path(__file__).parent / "recorded.json").read_text())
NUM = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?")
OVERCLAIM = re.compile(r"\b(proves?|proven|guarantee[sd]?|definitely|certain(?:ly)?|no doubt)\b", re.I)
MUST = {  # verdict -> words the memo must use, and why
    "invalid": (r"split", "say that the traffic split is broken"),
    "keep_running": (r"planned|sample|enough users", "say it stopped before the planned sample"),
    "running": (r"planned|enough|too early", "say it is still too early"),
}


def allowed(a):
    nums = set()
    def add(x, *scales):
        for s in scales or (1,):
            v = x * s
            for d in (0, 1, 2, 3):
                nums.add(round(v, d))
                nums.add(round(abs(v), d))
    for c in a["comparisons"]:
        r = c["res"]
        add(r["rel"], 100)
        for x in r.get("rel_ci", []):
            add(x, 100)
        add(r["control"], 1, 100)
        add(r["treatment"], 1, 100)
        add(r["p"])
        add(c["p_adj"])
    for g in a["guardrails"]:
        add(g["rel"], 100)
        add(g["control"], 100)
        add(g["treatment"], 100)
    if a["novelty"]:
        add(a["novelty"]["early"], 100)
        add(a["novelty"]["late"], 100)
    if a["series"]:
        add(a["series"][-1]["seq_p"])
    for x in (a["have"], a["need"], a["days"]):
        nums.add(x)
    return nums


def check(memo, a, e):
    problems = []
    if memo["verdict"] != a["verdict"]:
        problems.append(f"Says “{VERDICTS.get(memo['verdict'], memo['verdict'])}”, but the analysis says “{a['label']}”: {a['why']}")
    ok = allowed(a) | {e["planned_days"], 50, 1, 2, 3, 0.001, 0.05}
    text = memo["headline"] + " " + memo["body"]
    for m in NUM.finditer(text):
        n = float(m.group(0).replace(",", "").replace("+", ""))
        if not any(abs(abs(n) - x) < 0.051 for x in ok):
            problems.append(f"{m.group(0)} isn't in the analysis.")
    if a["verdict"] in MUST and not re.search(MUST[a["verdict"]][0], text, re.I):
        problems.append(f"Doesn't {MUST[a['verdict']][1]}.")
    if any(not c["ok"] and c["id"] == "guardrail" for c in a["checks"]) and not re.search(r"refund", text, re.I):
        problems.append("Doesn't mention the refund rate, the guardrail that decided this.")
    if a["novelty"] and a["novelty"]["faded"] and not re.search(r"first week|novelty", text, re.I):
        problems.append("Doesn't mention that the lift faded after the first week.")
    if OVERCLAIM.search(text):
        problems.append(f"Overclaims: “{OVERCLAIM.search(text).group(0)}”.")
    return problems


def fallback(a, e):
    """A plain memo written by code from the analysis: always correct, never pretty."""
    p = a["best"]
    r = p["res"]
    fails = [c["text"] for c in a["checks"] if not c["ok"]]
    body = (f"{e['name']}. {a['why']} {p['variant']} vs control on conversion: {r['rel'] * 100:+.1f}% "
            f"(interval {r['rel_ci'][0] * 100:+.1f}% to {r['rel_ci'][1] * 100:+.1f}%, p = {r['p']:.3f}, after adjustment {p['p_adj']:.3f}). ")
    if fails:
        body += "What decided it: " + " ".join(fails)
    return {"verdict": a["verdict"], "headline": a["label"] + ": " + e["name"], "body": body.strip(), "written_by": "code"}


def review(a, e):
    draft = RECORDED.get(e["id"])
    problems = check(draft, a, e) if draft else ["No draft."]
    return {"draft": draft, "problems": problems, "use": draft if not problems else fallback(a, e), "held_back": bool(problems)}
