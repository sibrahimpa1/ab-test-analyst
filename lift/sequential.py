"""Group-sequential tests: look at a running test on planned days and stop early when the evidence is
already strong enough, without inflating false wins.

Boundaries follow Lan and DeMets' O'Brien-Fleming-type spending function, so the looks don't have to be
evenly spaced and the last one costs almost nothing. The crossing probabilities come from the recursive
numerical integration of Armitage, McPherson and Rowe. web/engine.js holds the same code for the planner."""
import math

from .stats import phi, z_for

POINTS = 120  # Simpson intervals


def spent(t, alpha=0.05):
    """Two-sided error spent by information fraction t."""
    return 4 * (1 - phi(z_for(1 - alpha / 4) / math.sqrt(min(1.0, t))))


def _grid(c, t):
    edge = c * math.sqrt(t)
    h = 2 * edge / POINTS
    return [(-edge + i * h, (1 if i in (0, POINTS) else 4 if i % 2 else 2) * h / 3) for i in range(POINTS + 1)]


def _step(dens, b, dt, drift):
    """Density of the score at b after dt more information, from the paths still inside the boundary."""
    s = math.sqrt(dt)
    if dens is None:
        x = (b - drift * dt) / s
        return math.exp(-x * x / 2) / (s * math.sqrt(2 * math.pi))
    return sum(f * math.exp(-(((b - u - drift * dt) / s) ** 2) / 2) for u, f in dens) / (s * math.sqrt(2 * math.pi))


def _exit(dens, edge, dt, drift):
    """(chance of crossing up, chance of crossing down) at a boundary edge."""
    s = math.sqrt(dt)
    if dens is None:
        return 1 - phi((edge - drift * dt) / s), phi((-edge - drift * dt) / s)
    up = down = 0.0
    for u, f in dens:
        up += f * (1 - phi((edge - u - drift * dt) / s))
        down += f * phi((-edge - u - drift * dt) / s)
    return up, down


def bounds(times, alpha=0.05):
    """The |z| to reach at each look. times: increasing information fractions, the last at most 1."""
    out, dens, before, used = [], None, 0.0, 0.0
    for t in times:
        dt, target = t - before, spent(t, alpha) - used
        lo, hi = 0.0, 8.0
        for _ in range(48):
            c = (lo + hi) / 2
            if sum(_exit(dens, c * math.sqrt(t), dt, 0.0)) > target:
                lo = c
            else:
                hi = c
        c = (lo + hi) / 2
        out.append(c)
        dens = [(b, w * _step(dens, b, dt, 0.0)) for b, w in _grid(c, t)]
        before, used = t, spent(t, alpha)
    return out


def run(times, cs, drift):
    """Chance of stopping for a win at each look when the true effect has this drift (its z at full information)."""
    ups, stops, dens, before = [], [], None, 0.0
    for t, c in zip(times, cs):
        up, down = _exit(dens, c * math.sqrt(t), t - before, drift)
        ups.append(up)
        stops.append(up + down)
        dens = [(b, w * _step(dens, b, t - before, drift)) for b, w in _grid(c, t)]
        before = t
    return ups, stops


def design(looks, alpha=0.05, power=0.8):
    """Equally spaced looks: boundaries, how much longer the longest run is than a fixed test, and how
    much shorter the average run is when the effect is real."""
    fixed = z_for(1 - alpha / 2) + z_for(power)
    if looks <= 1:
        return {"times": [1.0], "bounds": [z_for(1 - alpha / 2)], "inflation": 1.0, "average": 1.0, "stop_by": [power]}
    times = [(i + 1) / looks for i in range(looks)]
    cs = bounds(times, alpha)
    lo, hi = fixed * 0.9, fixed * 1.3
    for _ in range(30):
        d = (lo + hi) / 2
        if sum(run(times, cs, d)[0]) < power:
            lo = d
        else:
            hi = d
    d = (lo + hi) / 2
    ups, stops = run(times, cs, d)
    inflation = (d / fixed) ** 2
    average = sum(t * s for t, s in zip(times, stops)) + (1 - sum(stops))
    total, stop_by = 0.0, []
    for u in ups:
        total += u
        stop_by.append(total)
    return {"times": times, "bounds": cs, "inflation": inflation, "average": average * inflation, "stop_by": stop_by}


def conditional_power(z, t, final, drift):
    """Chance of crossing the final boundary from here, if the true effect has this drift."""
    if t >= 1:
        return 1.0 if z >= final else 0.0
    return phi((z * math.sqrt(t) + drift * (1 - t) - final) / math.sqrt(1 - t))
