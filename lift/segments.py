"""Where did it work? Effects per segment, corrected for how many were looked at, and pulled toward the
overall effect by as much as the segments' own disagreement justifies. Also finds which segment a broken
split comes from."""
from . import stats as S


def _sum(rows, variants, dim):
    levels = list(rows[0]["seg"][dim])
    out = {lv: {v: [0, 0] for v in variants} for lv in levels}
    for r in rows:
        for lv in levels:
            u, c = r["seg"][dim][lv]
            out[lv][r["variant"]][0] += u
            out[lv][r["variant"]][1] += c
    return out


def _level(e, rows, dim, lv, x, cell, alpha):
    """One segment's effect. When the split was ramped, day by day like the main result."""
    c = e["variants"][0]
    if not e.get("ramp"):
        return S.proportion(cell[c][1], cell[c][0], cell[x][1], cell[x][0], alpha)
    days = {}
    for r in rows:
        days.setdefault(r["date"], {})[r["variant"]] = r["seg"][dim][lv]
    strata = []
    for d in sorted(days):
        s = []
        for v in (c, x):
            n, k = days[d].get(v, (0, 0))
            p = k / n if n else 0.0
            s += [n, p, p * (1 - p)]
        strata.append(tuple(s))
    return S.stratified(strata, alpha)


def analyse(e, rows, settings, expected):
    """expected: the planned number of users per variant, counted day by day."""
    if not rows or "seg" not in rows[0] or not sum(expected):
        return None
    v, groups, splits = e["variants"], [], []
    share = [x / sum(expected) for x in expected]
    for dim in rows[0]["seg"]:
        cells = _sum(rows, v, dim)
        for lv, c in cells.items():
            n = [c[x][0] for x in v]
            chi = sum((o - sum(n) * w) ** 2 / (sum(n) * w) for o, w in zip(n, share)) if sum(n) else 0.0
            splits.append({"dim": dim, "level": lv, "users": n, "p": S.chi2_sf(chi, len(v) - 1), "off": (n[-1] / (sum(n) * share[-1]) - 1) if sum(n) else 0.0})
        for x in v[1:]:
            levels = [dict(level=lv, users=c[v[0]][0] + c[x][0], res=_level(e, rows, dim, lv, x, c, settings["alpha"])) for lv, c in cells.items()]
            groups.append({"dim": dim, "variant": x, "levels": levels})
    every = [lv for g in groups for lv in g["levels"]]
    holm = S.holm([lv["res"]["p"] for lv in every], settings["alpha"])
    for lv, adj, sig in zip(every, holm["adjusted"], holm["significant"]):
        lv["p_adj"], lv["significant"] = adj, sig
    for g in groups:
        _pool(g)
    het = S.holm([g["het_p"] for g in groups], settings["alpha"])
    for g, adj, sig in zip(groups, het["adjusted"], het["significant"]):
        g["het_adj"], g["differs"] = adj, sig
    worst = min(splits, key=lambda s: s["p"])
    return {"groups": groups, "looked_at": len(every), "lucky": sum(lv["res"]["p"] < settings["alpha"] for lv in every), "found": sum(lv["significant"] for lv in every),
            "splits": splits, "split_source": worst if worst["p"] < settings["srm_p"] / len(splits) else None}


def _pool(g):
    """Cochran's Q for whether the levels really differ, and each level shrunk toward the mean (DerSimonian-Laird)."""
    y, var = [], []
    for lv in g["levels"]:
        r = lv["res"]
        y.append(r["rel"])
        var.append(max(1e-9, ((r["rel_ci"][1] - r["rel_ci"][0]) / 2 / 1.959964) ** 2))
    w = [1 / x for x in var]
    mean = sum(a * b for a, b in zip(w, y)) / sum(w)
    q, df = sum(a * (b - mean) ** 2 for a, b in zip(w, y)), len(y) - 1
    c = sum(w) - sum(a * a for a in w) / sum(w)
    tau2 = max(0.0, (q - df) / c) if c else 0.0
    g["het_p"], g["mean"] = S.chi2_sf(q, df), mean
    for lv, yy, vv in zip(g["levels"], y, var):
        lv["shrunk"] = mean + tau2 / (tau2 + vv) * (yy - mean)
