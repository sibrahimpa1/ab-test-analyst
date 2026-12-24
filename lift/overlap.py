"""Did two tests that ran at the same time change each other's result? For every pair that shared
visitors for a week or more: conversion in each combination of variants, and a test of whether the two
effects simply add up."""
import datetime as dt

from . import stats as S


def _days(e):
    a = dt.date(*map(int, e["start"].split("-")))
    return a, a + dt.timedelta(days=e["days"] - 1)


def pairs(experiments, min_days=7):
    out = []
    for i, a in enumerate(experiments):
        for b in experiments[i + 1:]:
            (a0, a1), (b0, b1) = _days(a), _days(b)
            lo, hi = max(a0, b0), min(a1, b1)
            if (hi - lo).days + 1 >= min_days:
                out.append((a, b, lo.isoformat(), hi.isoformat(), (hi - lo).days + 1))
    return out


def solve(m, y):
    """Gaussian elimination with partial pivoting."""
    n, m = len(y), [row[:] + [v] for row, v in zip(m, y)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        for r in range(i + 1, n):
            f = m[r][i] / m[i][i]
            m[r] = [x - f * z for x, z in zip(m[r], m[i])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (m[i][n] - sum(m[i][k] * x[k] for k in range(i + 1, n))) / m[i][i]
    return x


def interaction(grid):
    """grid[a][b] = [users, conversions]. Fits rate = base + effect of a + effect of b by weighted least
    squares; what is left over is the interaction, chi-square with (rows-1)(cols-1) degrees of freedom."""
    R, C, cells = len(grid), len(grid[0]), []
    for a in range(R):
        for b in range(C):
            n, k = grid[a][b]
            p = k / n if n else 0.0
            x = [1.0] + [float(a == i) for i in range(1, R)] + [float(b == j) for j in range(1, C)]
            cells.append((x, p, n / max(1e-9, p * (1 - p))))
    size = R + C - 1
    m = [[sum(w * x[i] * x[j] for x, _, w in cells) for j in range(size)] for i in range(size)]
    beta = solve(m, [sum(w * x[i] * p for x, p, w in cells) for i in range(size)])
    q = sum(w * (p - sum(u * v for u, v in zip(x, beta))) ** 2 for x, p, w in cells)
    return {"q": q, "p": S.chi2_sf(q, (R - 1) * (C - 1))}


def analyse(experiments, grids, alpha=0.05):
    """grids: {(id_a, id_b): grid}. Holm over all pairs; for each, the effect of one inside every arm of the other."""
    out = []
    for a, b, lo, hi, days in pairs(experiments):
        g = grids.get((a["id"], b["id"]))
        if not g:
            continue
        inside = [{"arm": bn, "res": S.proportion(g[0][j][1], g[0][j][0], g[1][j][1], g[1][j][0], alpha)} for j, bn in enumerate(b["variants"])] if len(a["variants"]) == 2 else []
        across = [{"arm": an, "res": S.proportion(g[i][0][1], g[i][0][0], g[i][1][1], g[i][1][0], alpha)} for i, an in enumerate(a["variants"])] if len(b["variants"]) == 2 else []
        out.append(dict(interaction(g), a=a["id"], b=b["id"], start=lo, end=hi, days=days, users=sum(c[0] for r in g for c in r), grid=g, inside=inside, across=across))
    h = S.holm([x["p"] for x in out], alpha)
    for x, adj, sig in zip(out, h["adjusted"], h["significant"]):
        x["p_adj"], x["found"] = adj, sig
    return out
