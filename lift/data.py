"""Synthetic experiments for a made-up online store, Fernwood Outdoor.
Each experiment is generated day by day from a fixed seed with a known truth, so the
evals can check that Lift reaches the right verdict. Exports look like GrowthBook's:
one row per day and variant with users, conversions, revenue sums and guardrail counts."""
import math
import random

COMPANY = "Fernwood Outdoor"
PEOPLE = {
    "ana": {"name": "Ana Ruiz", "title": "Experimentation analyst", "role": "analyst"},
    "jonah": {"name": "Jonah Park", "title": "Head of Growth (signs off decisions)", "role": "approver"},
}
SETTINGS = {"alpha": 0.05, "power": 0.8, "srm_p": 0.001, "guardrail_tolerance": 0.10, "novelty_split_day": 7, "tau2": 0.0001}
TODAY = "2026-12-02"


def _day(start, k):
    y, m, d = map(int, start.split("-"))
    import datetime as dt
    return (dt.date(y, m, d) + dt.timedelta(days=k)).isoformat()


EXPERIMENTS = [
    {"id": "E-101", "name": "Checkout button: “Pay now” → “Complete order”", "area": "Checkout", "owner": "ana", "start": "2026-10-26",
     "hypothesis": "Clearer wording on the final button lifts orders, because “Pay now” reads as an instant charge.",
     "variants": ["Control", "Complete order"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 28, "traffic": 6400,
     "truth": {"lift": [0.0, 0.07]}, "days": 28, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "ship"},
    {"id": "E-102", "name": "Free-shipping banner on product pages", "area": "Product page", "owner": "ana", "start": "2026-11-02",
     "hypothesis": "A free-shipping-over-€75 banner raises order value and conversion.",
     "variants": ["Control", "Banner"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 28, "traffic": 6400,
     "truth": {"lift": [0.0, 0.03], "bot_share": 0.05}, "days": 28, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "invalid"},
    {"id": "E-103", "name": "New pricing page layout", "area": "Pricing", "owner": "ana", "start": "2026-11-16",
     "hypothesis": "Comparing plans side by side helps visitors choose, so more of them buy.",
     "variants": ["Control", "Side by side"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 28, "traffic": 6400,
     "truth": {"lift": [0.0, 0.0], "early_luck": 0.12}, "days": 5, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "keep_running"},
    {"id": "E-104", "name": "Onboarding checklist after first order", "area": "Account", "owner": "ana", "start": "2026-10-19",
     "hypothesis": "A checklist after the first order brings customers back for a second one.",
     "variants": ["Control", "Checklist"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 28, "traffic": 6400,
     "truth": {"lift": [0.0, 0.01], "novelty": 0.30}, "days": 28, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "dont_ship"},
    {"id": "E-105", "name": "“Pairs well with” recommendations", "area": "Product page", "owner": "ana", "start": "2026-10-12",
     "hypothesis": "Showing matching gear sells more, and more per order.",
     "variants": ["Control", "Recommendations"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 28, "traffic": 6400,
     "truth": {"lift": [0.0, 0.08], "refund_lift": 0.45}, "days": 28, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "dont_ship"},
    {"id": "E-106", "name": "Homepage hero: three new images", "area": "Homepage", "owner": "ana", "start": "2026-10-26",
     "hypothesis": "A hero image that shows the gear in use gets more visitors to shop.",
     "variants": ["Control", "Trail", "Campfire", "Summit"], "weights": [1, 1, 1, 1], "baseline": 0.032, "mde": 0.10, "planned_days": 28, "traffic": 9600,
     "truth": {"lift": [0.0, 0.0, 0.0, 0.0]}, "days": 28, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "no_win"},
    {"id": "E-107", "name": "Search autocomplete with product images", "area": "Search", "owner": "ana", "start": "2026-11-26",
     "hypothesis": "Images in autocomplete get shoppers to the right product faster.",
     "variants": ["Control", "Image suggestions"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 21, "traffic": 6400,
     "truth": {"lift": [0.0, 0.05]}, "days": 7, "status": "running", "guardrail": "refund_rate", "truth_verdict": "running"},
]
SEEDS = {"E-101": 3, "E-102": 5, "E-103": 4, "E-104": 7, "E-105": 13, "E-106": 8, "E-107": 17}


def _binom(rnd, n, p):
    if n <= 0:
        return 0
    mu, sd = n * p, math.sqrt(n * p * (1 - p))
    return max(0, min(n, int(round(rnd.gauss(mu, sd)))))


def generate(e):
    rnd = random.Random(SEEDS[e["id"]])
    rows = []
    w = [x / sum(e["weights"]) for x in e["weights"]]
    t = e["truth"]
    for k in range(e["days"]):
        day = _day(e["start"], k)
        weekend = 0.8 if k % 7 in (5, 6) else 1.0
        total = int(e["traffic"] * weekend)
        for vi, v in enumerate(e["variants"]):
            users = _binom(rnd, total, w[vi]) if vi else int(total * w[vi])
            lift = t["lift"][vi]
            if vi and "novelty" in t:
                lift += t["novelty"] * math.exp(-k / 3.0)
            if vi and "early_luck" in t and k < 5:
                lift += t["early_luck"]
            bots = int(users * t.get("bot_share", 0)) if vi else 0
            conv = _binom(rnd, users, e["baseline"] * (1 + lift))
            rev_mean, rev_sd = 64.0, 38.0
            rev = sum(max(5.0, rnd.gauss(rev_mean, rev_sd)) for _ in range(conv))
            sq = conv * (rev_mean ** 2 + rev_sd ** 2) * rnd.uniform(0.95, 1.05)
            refund_p = 0.05 * (1 + (t.get("refund_lift", 0) if vi else 0))
            rows.append({"date": day, "variant": v, "users": users + bots, "conversions": conv, "revenue": round(rev, 2), "revenue_sq": round(sq, 2),
                         "refunds": _binom(rnd, conv, refund_p), "add_to_cart": _binom(rnd, users, e["baseline"] * 3.1 * (1 + lift * 0.6))})
    return rows


EXPORTS = {e["id"]: generate(e) for e in EXPERIMENTS}
