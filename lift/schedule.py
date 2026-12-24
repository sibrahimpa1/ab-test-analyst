"""The testing calendar. Tests on one surface share its visitors, launches and stops stay out of code
freezes, and a test runs until it has the users it needs, in whole weeks. conflicts() says what is wrong
with a plan; autoplan() finds one that breaks no hard rule and gets the valuable tests done first.
Days are whole numbers since 1970, so web/engine.js gives the same answers."""
import datetime as dt
import math

from .stats import sample_size

EPOCH = dt.date(1970, 1, 1)
LONGEST = 56  # past eight weeks cookies expire and the visitors change
BUDGET = 20000  # swaps to try on a surface, divided by the square of its tests, so a long plan stays quick


def day(iso):
    return (dt.date(*map(int, iso.split("-"))) - EPOCH).days


def iso(n):
    return (EPOCH + dt.timedelta(days=n)).isoformat()


def length(t, traffic, alpha=0.05, power=0.8):
    """Days to reach the sample at this share of the surface's visitors, in whole weeks, two at least."""
    if t.get("days"):
        return t["days"]
    need = sample_size(t["baseline"], t["mde"], alpha / (t["arms"] - 1), power)
    days = math.ceil(need * t["arms"] * 100 / (traffic[t["surface"]] * t["share"]))
    return max(2, math.ceil(days / 7)) * 7


def _frozen(n, freezes):
    return next((f for f in freezes if day(f["from"]) <= n <= day(f["to"])), None)


def spans(tests, traffic):
    """{id: (first day, first day after it)}"""
    return {t["id"]: (day(t["start"]), day(t["start"]) + length(t, traffic)) for t in tests}


def conflicts(tests, traffic, freezes, today, wary=()):
    """wary: pairs of surfaces whose tests have changed each other's results before (a note, not a rule)."""
    at, out = spans(tests, traffic), []
    near = {tuple(sorted(w)) for w in wary}
    for i, t in enumerate(tests):
        a, b = at[t["id"]]
        if t["status"] == "planned":
            if a < day(today):
                out.append({"kind": "past", "ids": [t["id"]], "from": a, "to": a})
            for n, what in ((a, "starts"), (b, "ends")):
                f = _frozen(n, freezes)
                if f:
                    out.append({"kind": "freeze", "ids": [t["id"]], "from": n, "to": n, "what": what, "name": f["name"]})
            if b - a > LONGEST:
                out.append({"kind": "long", "ids": [t["id"]], "from": a, "to": b, "days": b - a})
        for u in tests[i + 1:]:
            c, d = at[u["id"]]
            if a < d and c < b and tuple(sorted((t["surface"], u["surface"]))) in near:
                out.append({"kind": "wary", "ids": [t["id"], u["id"]], "from": max(a, c), "to": min(b, d)})
    for s in sorted({t["surface"] for t in tests}):
        here = [t for t in tests if t["surface"] == s]
        edges = sorted({n for t in here for n in at[t["id"]]})
        run = None
        for lo, hi in zip(edges, edges[1:]):
            on = [t for t in here if at[t["id"]][0] <= lo and at[t["id"]][1] >= hi]
            total = sum(t["share"] for t in on)
            if total <= 100:
                continue
            if run and run["to"] == lo:
                run["to"], run["share"] = hi, max(run["share"], total)
                run["ids"] += [t["id"] for t in on if t["id"] not in run["ids"]]
            else:
                run = {"kind": "traffic", "ids": [t["id"] for t in on], "from": lo, "to": hi, "share": total, "surface": s}
                out.append(run)
    return out


def _earliest(t, placed, traffic, freezes, first):
    """The first day it fits. That is always today, a day another test ends, or a day that puts this
    test's start or end just past a freeze, so only those are tried."""
    n = length(t, traffic)
    after = [day(f["to"]) + 1 for f in freezes]
    for a in sorted({first, *(e for _, _, e in placed), *after, *(x - n for x in after)}):
        if a < first or _frozen(a, freezes) or _frozen(a + n, freezes):
            continue
        # a window is busiest at its start or where another test starts
        points = [a] + [s for _, s, _ in placed if a < s < a + n]
        if all(sum(sh for sh, s, e in placed if s <= p < e) + t["share"] <= 100 for p in points):
            return a
    raise ValueError("no room")  # can't happen: after every test and freeze there is always room


def _place(order, busy, traffic, freezes, first):
    busy, starts, cost = list(busy), {}, 0
    for t in order:
        a = _earliest(t, busy, traffic, freezes, first)
        end = a + length(t, traffic)
        busy.append((t["share"], a, end))
        starts[t["id"]] = a
        cost += t["value"] * (end - first)
    return starts, cost


def autoplan(tests, traffic, freezes, today):
    """Greedy by value per day of traffic, then swaps for as long as a swap finishes valuable tests
    sooner. Surfaces don't share visitors, so each is planned by itself. Running tests, and planned
    ones a person pinned, stay where they are."""
    first, starts = day(today) + 1, {}
    for surface in sorted({t["surface"] for t in tests}):
        here = [t for t in tests if t["surface"] == surface]
        busy = [(t["share"], day(t["start"]), day(t["start"]) + length(t, traffic)) for t in here if t["status"] != "planned" or t.get("pinned")]
        order = sorted((t for t in here if t["status"] == "planned" and not t.get("pinned")), key=lambda t: (-t["value"] / (length(t, traffic) * t["share"]), t["id"]))
        best, cost = _place(order, busy, traffic, freezes, first)
        tries, better = BUDGET // max(1, len(order) ** 2), True
        while better and tries > 0:
            better = False
            for i in range(len(order)):
                for j in range(i + 1, len(order)):
                    if tries <= 0:
                        break
                    tries -= 1
                    o = order[:]
                    o[i], o[j] = o[j], o[i]
                    s, c = _place(o, busy, traffic, freezes, first)
                    if c < cost:
                        order, best, cost, better = o, s, c, True
        starts.update(best)
    return [dict(t, start=iso(starts[t["id"]])) if t["id"] in starts else t for t in tests]
