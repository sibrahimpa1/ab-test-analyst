"""Every statistic Lift reports, in plain Python (standard library only), so the numbers in a
memo always come from here and never from the model."""
import math


def phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def two_sided(z):
    """Two-sided p-value. erfc keeps its precision far into the tail, where 1 - phi(z) rounds to 0."""
    return math.erfc(abs(z) / math.sqrt(2))


def z_for(p):
    """Inverse normal CDF (Acklam's approximation, |error| < 1.2e-9 after one Newton step)."""
    if not 0 < p < 1:
        raise ValueError("p must be in (0, 1)")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549671010349718e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    lo = 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    elif p <= 1 - lo:
        q = p - 0.5
        r = q * q
        x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    else:
        q = math.sqrt(-2 * math.log(1 - p))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    e = phi(x) - p
    return x - e * math.sqrt(2 * math.pi) * math.exp(x * x / 2)


def srm(counts, weights):
    """Sample ratio mismatch: chi-square test of assignment counts against the planned split."""
    n = sum(counts)
    if n == 0:
        return {"chi2": 0.0, "p": 1.0, "expected": [0.0] * len(counts)}
    exp = [n * w / sum(weights) for w in weights]
    chi = sum((o - e) ** 2 / e for o, e in zip(counts, exp))
    df = len(counts) - 1
    # chi-square survival for df=1 and df=2..3 via the regularised gamma series
    p = chi2_sf(chi, df)
    return {"chi2": chi, "p": p, "expected": exp}


def chi2_sf(x, k):
    if x <= 0:
        return 1.0
    s, a = k / 2.0, x / 2.0
    if a > s + 1:  # upper tail by continued fraction: exact where 1 - lower would round to 0
        tiny = 1e-300
        b = a + 1 - s
        c, d = 1 / tiny, 1 / b
        h = d
        for i in range(1, 500):
            an = -i * (i - s)
            b += 2
            d = an * d + b
            d = 1 / (d if abs(d) > tiny else tiny)
            c = b + an / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
            if abs(d * c - 1) < 1e-15:
                break
        return math.exp(-a + s * math.log(a) - math.lgamma(s)) * h
    # lower regularised gamma by series, then 1 - P
    term, total, n = 1.0 / s, 1.0 / s, 1
    while abs(term) > 1e-15 * abs(total) and n < 500:
        term *= a / (s + n)
        total += term
        n += 1
    lower = math.exp(-a + s * math.log(a) - math.lgamma(s)) * total
    return max(0.0, 1.0 - lower)


def proportion(c_conv, c_n, t_conv, t_n, alpha=0.05):
    """Difference in conversion rate, relative lift with a delta-method interval, two-sided p."""
    pc, pt = c_conv / c_n if c_n else 0.0, t_conv / t_n if t_n else 0.0
    if not c_n or not t_n:  # nobody in one of the variants yet: nothing to compare
        return {"control": pc, "treatment": pt, "diff": 0.0, "ci": [-1.0, 1.0], "rel": 0.0, "rel_ci": [-1.0, 1.0], "z": 0.0, "p": 1.0, "se": 0.0, "beat": 0.5}
    se = math.sqrt(pc * (1 - pc) / c_n + pt * (1 - pt) / t_n)
    diff = pt - pc
    z = diff / se if se else 0.0
    p = two_sided(z)
    zc = z_for(1 - alpha / 2)
    rel = diff / pc if pc else 0.0
    se_rel = math.sqrt((pt * (1 - pt) / t_n) / pc ** 2 + (pt ** 2) * (pc * (1 - pc) / c_n) / pc ** 4) if pc else 0.0
    return {"control": pc, "treatment": pt, "diff": diff, "ci": [diff - zc * se, diff + zc * se], "rel": rel,
            "rel_ci": [rel - zc * se_rel, rel + zc * se_rel], "z": z, "p": p, "se": se, "beat": phi(z)}


def means(c_n, c_sum, c_sq, t_n, t_sum, t_sq, alpha=0.05):
    """Welch comparison of a per-user value (revenue per visitor) from sums and sums of squares."""
    if c_n < 2 or t_n < 2:
        return {"control": 0.0, "treatment": 0.0, "diff": 0.0, "ci": [0.0, 0.0], "rel": 0.0, "rel_ci": [-1.0, 1.0], "p": 1.0, "z": 0.0, "se": 0.0}
    mc, mt = c_sum / c_n, t_sum / t_n
    vc = max(0.0, (c_sq - c_n * mc * mc) / (c_n - 1))
    vt = max(0.0, (t_sq - t_n * mt * mt) / (t_n - 1))
    se = math.sqrt(vc / c_n + vt / t_n)
    diff = mt - mc
    z = diff / se if se else 0.0
    zc = z_for(1 - alpha / 2)
    return {"control": mc, "treatment": mt, "diff": diff, "ci": [diff - zc * se, diff + zc * se], "rel": diff / mc if mc else 0.0,
            "rel_ci": [(diff - zc * se) / mc, (diff + zc * se) / mc] if mc else [0.0, 0.0],
            "p": two_sided(z), "z": z, "se": se}


def sample_size(baseline, mde_rel, alpha=0.05, power=0.8, arms=2):
    """Users per arm to detect a relative lift of mde_rel on a conversion rate."""
    p1, p2 = baseline, baseline * (1 + mde_rel)
    za, zb = z_for(1 - alpha / 2), z_for(power)
    pbar = (p1 + p2) / 2
    n = ((za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2) / (p2 - p1) ** 2
    return math.ceil(n)


def power_at(baseline, mde_rel, n_per_arm, alpha=0.05):
    p1, p2 = baseline, baseline * (1 + mde_rel)
    se = math.sqrt(p1 * (1 - p1) / n_per_arm + p2 * (1 - p2) / n_per_arm)
    return phi(abs(p2 - p1) / se - z_for(1 - alpha / 2))


def msprt_p(diffs, variances, tau2):
    """Always-valid p-value (mixture SPRT) over a sequence of looks: what a test that allows peeking says."""
    p = 1.0
    for d, v in zip(diffs, variances):
        if v <= 0:
            continue
        lam = math.sqrt(v / (v + tau2)) * math.exp(tau2 * d * d / (2 * v * (v + tau2)))
        p = min(p, 1 / lam if lam > 0 else 1.0)
    return min(1.0, p)


def holm(pvalues, alpha=0.05):
    """Holm step-down: which hypotheses survive when many metrics or variants are tested."""
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    keep = [False] * len(pvalues)
    adj = [1.0] * len(pvalues)
    running = 0.0
    m = len(pvalues)
    for rank, i in enumerate(order):
        a = min(1.0, (m - rank) * pvalues[i])
        running = max(running, a)
        adj[i] = running
    for rank, i in enumerate(order):
        if pvalues[i] <= alpha / (m - rank):
            keep[i] = True
        else:
            break
    return {"adjusted": adj, "significant": keep}
