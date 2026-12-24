"""Reads a test from a CSV with one row per day and variant, and judges it by the same rules as the desk.
web/reader.js holds the same code, so the demo reads a file without sending it anywhere;
tests/test_reader.py requires both to give the same answer, and the same error, on the same file."""
import datetime as dt
import math
import re
import unicodedata

from . import analysis as A, stats as S
from .data import EXPORTS, EXPERIMENTS, SETTINGS

MAX_CHARS, MAX_DAYS, MAX_VARIANTS = 50_000, 400, 5
COLUMNS = {
    "date": ("date", "day"), "variant": ("variant", "variation", "group", "arm", "bucket", "experience"),
    "users": ("users", "visitors", "unique_visitors", "exposures", "participants"), "conversions": ("conversions", "converted", "orders", "purchases", "signups"),
}
CONTROL = re.compile(r"^(control|original|baseline|a|off|0)$", re.I)
DATE = re.compile(r"^(20[0-9]{2})-([0-9]{2})-([0-9]{2})(?:[T ][0-9:.Z+-]*)?$")
WHOLE = re.compile(r"^(?:[0-9]{1,12}(?:\.0+)?|[0-9]{1,3}(?:,[0-9]{3}){1,3})$")
EDGES = re.compile("^[ \\t\u00a0]+|[ \\t\u00a0]+$")
SHORT = "Enough users, but less than a week. Weekdays and weekends bring different people."
EXAMPLES = (("E-101", "Clean win"), ("E-103", "Early peek"), ("E-102", "Broken split"))


def _table(text):
    """[(line number, cells)], blank lines left out. Quotes work as in RFC 4180; the separator is , ; or a tab."""
    head = next((x for x in text.split("\n") if EDGES.sub("", x)), "")
    sep = max(",;\t", key=head.count)
    rows, cells, cell, quoted, line, began = [], [], "", False, 1, 1
    i, n = 0, len(text)
    while i <= n:
        ch = text[i] if i < n else "\n"
        if i == n and quoted:
            raise ValueError(f"Line {began}: a quote is never closed.")
        if quoted:
            if ch == '"' and text[i + 1:i + 2] == '"':
                cell, i = cell + '"', i + 1
            elif ch == '"':
                quoted = False
            else:
                cell += ch
                line += ch == "\n"
        elif ch == '"' and not EDGES.sub("", cell):
            cell, quoted = "", True
        elif ch == sep or ch == "\n":
            cells.append(EDGES.sub("", cell))
            cell = ""
            if ch == "\n":
                if any(cells):
                    rows.append((began, cells))
                cells, line = [], line + 1
                began = line
        else:
            cell += ch
        i += 1
    return rows


def _whole(text, line, name):
    if not WHOLE.match(text):
        raise ValueError(f"Line {line}: {name} must be a whole number.")
    return int(text.split(".")[0].replace(",", ""))


def parse(text):
    """[{date, variant, users, conversions}] in file order. Every refusal names the line, in words for the person who has the file."""
    text = unicodedata.normalize("NFC", text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n"))
    if len(text) > MAX_CHARS:
        raise ValueError("That file is too long. It needs one row per day and variant.")
    table = _table(text)
    if not table:
        raise ValueError("The file is empty.")
    names = [re.sub(r"[ _-]+", "_", c.lower()) for c in table[0][1]]
    at = {}
    for col, known in COLUMNS.items():
        hits = [i for i, x in enumerate(names) if x in known]
        if not hits:
            raise ValueError(f"No {col} column. The first line must name date, variant, users and conversions.")
        if len(hits) > 1:
            raise ValueError(f"Two columns could be {col}. Keep one.")
        at[col] = hits[0]
    out, seen, variants, days = [], set(), [], set()
    for line, cells in table[1:]:
        if len(cells) != len(names):
            raise ValueError(f"Line {line}: {len(cells)} values, but the first line names {len(names)}.")
        d = DATE.match(cells[at["date"]])
        try:
            date = dt.date(int(d[1]), int(d[2]), int(d[3])).isoformat() if d else None
        except ValueError:
            date = None
        if not date:
            raise ValueError(f"Line {line}: write the date as 2026-12-01.")
        v = cells[at["variant"]]
        if not v or len(v) > 60 or "\n" in v:
            raise ValueError(f"Line {line}: the variant needs a name of up to 60 characters.")
        users, conv = _whole(cells[at["users"]], line, "users"), _whole(cells[at["conversions"]], line, "conversions")
        if conv > users:
            raise ValueError(f"Line {line}: more conversions than users. Count each user once.")
        if (date, v) in seen:
            raise ValueError(f"Line {line}: a second row for this day and variant. Add them up first.")
        seen.add((date, v))
        days.add(date)
        if v not in variants:
            variants.append(v)
        out.append({"date": date, "variant": v, "users": users, "conversions": conv})
    if len(variants) < 2:
        raise ValueError("The file needs at least two variants.")
    if len(variants) > MAX_VARIANTS:
        raise ValueError(f"The file has {len(variants)} variants; {MAX_VARIANTS} is the most.")
    if len(days) > MAX_DAYS:
        raise ValueError(f"The file has {len(days)} days; {MAX_DAYS} is the most.")
    return out, variants


def read(text, control=None, mde=0.08, split=None):
    """control: a variant's name, or None to guess it. split: planned shares, control first and the rest in file
    order, or None for equal. mde: the smallest lift worth finding, which sets how many users are needed."""
    rows, names = parse(text)
    if control is None:
        control = next((v for v in names if CONTROL.match(v)), names[0])
    if control not in names:
        raise ValueError("No variant has the name chosen as control.")
    if isinstance(mde, bool) or not isinstance(mde, (int, float)) or not 0.005 <= mde <= 1:
        raise ValueError("The smallest lift must be from 0.5% to 100%.")
    v = [control] + [x for x in names if x != control]
    split = [1] * len(v) if split is None else split
    if len(split) != len(v) or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x <= 1e6 for x in split):
        raise ValueError(f"The planned split needs {len(v)} numbers, such as {'/'.join(['50'] * 2 if len(v) == 2 else ['1'] * len(v))}.")
    rows = [dict(r, revenue=0.0, revenue_sq=0.0, refunds=0, add_to_cart=0) for r in rows]
    tot = A.totals(rows, v)
    for x in v:
        if not tot[x]["users"]:
            raise ValueError(f"No users in {x}.")
    base, alpha = tot[control]["conversions"] / tot[control]["users"], SETTINGS["alpha"]
    if not base:
        raise ValueError(f"No conversions in {control}, so there is no rate to compare with.")
    if base * (1 + mde) >= 1:
        raise ValueError("That lift would take conversion past 100%. Choose a smaller one.")

    days = sorted({r["date"] for r in rows})
    counts = [tot[x]["users"] for x in v]
    srm = S.srm(counts, split)
    need, have = S.sample_size(base, mde, alpha, SETTINGS["power"]), min(counts)
    full = have >= need and len(days) >= 7
    e = {"variants": v, "status": "stopped"}
    pooled = [S.proportion(tot[control]["conversions"], counts[0], tot[x]["conversions"], n, alpha) for x, n in zip(v[1:], counts[1:])]
    mix = None
    if len(v) == 2:  # days weighed equally in both variants: a different answer means the traffic shifted between them
        same = A.by_day(e, rows, v[1], "conversions")
        mix = {"pooled": pooled[0], "same": same, "moved": abs(pooled[0]["diff"] - same["diff"]) > max(pooled[0]["se"], same["se"])}
        e["ramp"] = mix["moved"]
    comps = [{"variant": x, "metric": "Conversion rate", "res": mix["same"] if mix and mix["moved"] else r, "cuped": None} for x, r in zip(v[1:], pooled)]
    holm = S.holm([c["res"]["p"] for c in comps], alpha)
    for c, adj, sig in zip(comps, holm["adjusted"], holm["significant"]):
        c["p_adj"], c["significant"] = adj, sig
    series = A.cumulative(e, rows) if mix else []
    nov = None
    if mix and len(days) > SETTINGS["novelty_split_day"] + 7:
        cut = days[SETTINGS["novelty_split_day"] - 1]
        early, late = (_pair(e, [r for r in rows if (r["date"] <= cut) == first], alpha) for first in (True, False))
        nov = {"early": early["rel"], "late": late["rel"], "late_ci": late["rel_ci"], "faded": early["p"] < alpha and early["rel"] > 0 and late["rel_ci"][0] <= 0}
    verdict, why = A.decide(e, srm["p"] >= SETTINGS["srm_p"], full, not full, comps, [], nov)
    if verdict == "keep_running":
        why = SHORT if have >= need else "Not enough users yet. An early difference on a small sample is usually noise."
    checks = [{"id": "srm", "ok": srm["p"] >= SETTINGS["srm_p"], "detail": {"p": srm["p"], "counts": counts, "expected": srm["expected"]}},
              {"id": "power", "ok": full, "detail": {"power": S.power_at(base, mde, have, alpha)}},
              {"id": "multiple", "ok": True, "detail": {}}]
    if mix:
        checks += [{"id": "peeking", "ok": full, "detail": {"seq_p": series[-1]["seq_p"]}}] + ([{"id": "novelty", "ok": not nov["faded"], "detail": {}}] if nov else [])
        checks.append({"id": "mix", "ok": not mix["moved"], "detail": {}})
    more = 0 if full else max(7 - len(days), math.ceil(need * len(days) / have) - len(days), 1)
    at = {(r["date"], r["variant"]): r["users"] for r in rows}
    return {"variants": v, "verdict": verdict, "why": why, "checks": checks, "comparisons": comps, "best": max(comps, key=lambda c: c["res"]["rel"]), "series": series,
            "novelty": nov, "mix": mix, "days": len(days), "need": need, "have": have, "more_days": more, "looks": None, "segments": None, "guardrails": [],
            "daily": [{"date": d, "users": [at.get((d, x), 0) for x in v]} for d in days]}


def _pair(e, rows, alpha):
    c, t = e["variants"]
    if e.get("ramp"):
        return A.by_day(e, rows, t, "conversions")
    tot = A.totals(rows, e["variants"])
    return S.proportion(tot[c]["conversions"], tot[c]["users"], tot[t]["conversions"], tot[t]["users"], alpha)


def examples():
    """Three of the demo's tests as files, for someone who has none at hand."""
    out = []
    for eid, name in EXAMPLES:
        e = next(e for e in EXPERIMENTS if e["id"] == eid)
        out.append({"name": name, "file": eid + ".csv", "csv": "date,variant,users,conversions\n" + "".join(f"{r['date']},{r['variant']},{r['users']},{r['conversions']}\n" for r in EXPORTS[e["id"]])})
    return out
