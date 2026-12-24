"""Synthetic experiments for a made-up online store, Fernwood Outdoor.
Each experiment is generated day by day from a fixed seed with a known truth, so the
evals can check that Lift reaches the right verdict. Exports look like GrowthBook's:
one row per day and variant with users, conversions, revenue sums and guardrail counts, the
same users split by segment, and sums of a pre-test covariate (visits in the 28 days before)."""
import datetime as dt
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
    return (dt.date(y, m, d) + dt.timedelta(days=k)).isoformat()


# Segment: share of visitors, and conversion relative to the average.
SEGMENTS = {
    "Device": {"Mobile": (0.62, 0.80), "Desktop": (0.38, 1.33)},
    "Customer": {"New": (0.72, 0.70), "Returning": (0.28, 1.77)},
    "Market": {"Germany": (0.42, 1.00), "France": (0.24, 0.95), "Netherlands": (0.20, 1.08), "Nordics": (0.14, 0.97)},
}
VISITS = {"mean": 1.24, "buyers": 5.4, "sd": 1.65}  # visits before the test: everyone, and people who then bought

EXPERIMENTS = [
    {"id": "E-099", "name": "Size guide inside the product gallery", "area": "Product page", "owner": "ana", "start": "2026-09-21",
     "hypothesis": "Seeing the size guide next to the photos removes the main reason to leave without buying.",
     "variants": ["Control", "In gallery"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 28, "traffic": 6400, "looks": [7, 14, 21, 28],
     "truth": {"lift": [0.0, 0.15]}, "days": 14, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "ship"},
    {"id": "E-100", "name": "Gift wrapping offered in the cart", "area": "Cart", "owner": "ana", "start": "2026-11-09",
     "hypothesis": "Offering gift wrapping in the cart sells more orders before the holidays.",
     "variants": ["Control", "Gift wrap"], "weights": [1, 1], "ramp": [{"day": 0, "weights": [9, 1]}, {"day": 10, "weights": [1, 1]}],
     "baseline": 0.032, "mde": 0.09, "planned_days": 28, "traffic": 7600,
     "truth": {"lift": [0.0, -0.10], "season": {"from": 10, "before": 0.72, "after": 1.28}}, "days": 28, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "dont_ship"},
    {"id": "E-101", "name": "Checkout button: “Pay now” → “Complete order”", "area": "Checkout", "owner": "ana", "start": "2026-10-26",
     "hypothesis": "Clearer wording on the final button lifts orders, because “Pay now” reads as an instant charge.",
     "variants": ["Control", "Complete order"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 28, "traffic": 6400,
     "truth": {"lift": [0.0, 0.07], "segments": {"Device": {"Mobile": 0.21, "Desktop": -0.05}}}, "days": 28, "status": "stopped", "guardrail": "refund_rate", "truth_verdict": "ship"},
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
SEEDS = {"E-099": 2, "E-100": 6, "E-101": 3, "E-102": 5, "E-103": 4, "E-104": 7, "E-105": 13, "E-106": 8, "E-107": 17}


def _binom(rnd, n, p):
    if n <= 0:
        return 0
    mu, sd = n * p, math.sqrt(n * p * (1 - p))
    return max(0, min(n, int(round(rnd.gauss(mu, sd)))))


def generate(e):
    rnd = random.Random(SEEDS[e["id"]])
    rows, chances = [], []
    t = e["truth"]
    for k in range(e["days"]):
        day = _day(e["start"], k)
        weekend = 0.8 if k % 7 in (5, 6) else 1.0
        total = int(e["traffic"] * weekend)
        plan = weights_on(e, k)
        w = [x / sum(plan) for x in plan]
        base = e["baseline"]
        if "season" in t:
            base *= t["season"]["before" if k < t["season"]["from"] else "after"]
        for vi, v in enumerate(e["variants"]):
            users = _binom(rnd, total, w[vi]) if vi else int(total * w[vi])
            lift = t["lift"][vi]
            if vi and "novelty" in t:
                lift += t["novelty"] * math.exp(-k / 3.0)
            if vi and "early_luck" in t and k < 5:
                lift += t["early_luck"]
            bots = int(users * t.get("bot_share", 0)) if vi else 0
            conv = _binom(rnd, users, base * (1 + lift))
            chances.append(base * (1 + lift))
            rev_mean, rev_sd = 64.0, 38.0
            rev = sum(max(5.0, rnd.gauss(rev_mean, rev_sd)) for _ in range(conv))
            sq = conv * (rev_mean ** 2 + rev_sd ** 2) * rnd.uniform(0.95, 1.05)
            refund_p = 0.05 * (1 + (t.get("refund_lift", 0) if vi else 0))
            rows.append({"date": day, "variant": v, "users": users + bots, "conversions": conv, "revenue": round(rev, 2), "revenue_sq": round(sq, 2),
                         "refunds": _binom(rnd, conv, refund_p), "add_to_cart": _binom(rnd, users, base * 3.1 * (1 + lift * 0.6))})
    describe(e, rows, chances)
    return rows


def weights_on(e, k):
    """The planned split on day k: a test that is ramped up changes it while it runs."""
    return next((r["weights"] for r in reversed(e.get("ramp", [])) if k >= r["day"]), e["weights"])


def _split(rnd, n, shares):
    """n people over the levels, multinomial with these shares."""
    out, left, rest = [], n, sum(shares)
    for s in shares[:-1]:
        k = _binom(rnd, left, min(1.0, s / rest)) if left else 0
        out.append(k)
        left, rest = left - k, rest - s
    return out + [left]


SEED = 5005


def describe(e, rows, chances):
    """Adds who the users were, given the totals already drawn: segments and visits before the test.
    Neither may depend on the variant (a variant can't change the past), so where the variant wins
    extra buyers, the people left over are adjusted to keep each group's make-up the same on average.
    Bots land in one segment and have no history, which is how a broken split gives itself away."""
    rnd, t = random.Random(SEEDS[e["id"]] + SEED), e["truth"]
    for r, p in zip(rows, chances):
        treated = r["variant"] != e["variants"][0]
        bots = r["users"] - round(r["users"] / (1 + t.get("bot_share", 0))) if treated else 0
        people, bought = r["users"] - bots, r["conversions"]
        r["seg"] = {}
        for dim, levels in SEGMENTS.items():
            lift = t.get("segments", {}).get(dim, {}) if treated else {}
            buy = [s * m * (1 + lift.get(lv, 0)) for lv, (s, m) in levels.items()]
            yes = _split(rnd, bought, buy)
            no = _split(rnd, people - bought, [s - p * b / sum(buy) for (s, _), b in zip(levels.values(), buy)])
            r["seg"][dim] = {lv: [y + n + (bots if i == 0 and dim == "Market" or lv in ("Desktop", "New") else 0), y] for i, (lv, y, n) in enumerate(zip(levels, yes, no))}
        sd, avg = VISITS["sd"], r["revenue"] / bought if bought else 0.0
        idle = (VISITS["mean"] - p * VISITS["buyers"]) / (1 - p)
        a = max(0.0, rnd.gauss((people - bought) * idle, sd * math.sqrt(max(0, people - bought))))
        b = max(0.0, rnd.gauss(bought * VISITS["buyers"], sd * math.sqrt(bought)))
        r["pre"], r["pre_conv"], r["pre_rev"] = round(a + b), round(b), round(b * avg, 2)
        r["pre_sq"] = round((people - bought) * (idle ** 2 + sd ** 2) + bought * (VISITS["buyers"] ** 2 + sd ** 2))


def overlap_grid(a, b, start, days, change=0.0, share=0.92):
    """Visitors in both tests over the shared days, by the pair of variants they saw. change: how much
    b's treatment moves a's lift, the planted interaction."""
    rnd = random.Random(SEEDS[a["id"]] * 101 + SEEDS[b["id"]])
    last, w = _day(start, days - 1), [x / sum(b["weights"]) for x in b["weights"]]
    grid = []
    for i, v in enumerate(a["variants"]):
        rows = [r for r in EXPORTS[a["id"]] if r["variant"] == v and start <= r["date"] <= last]
        users, conv = _binom(rnd, sum(r["users"] for r in rows), share), _binom(rnd, sum(r["conversions"] for r in rows), share)
        lifts = b["truth"]["lift"]
        bought = _split(rnd, conv, [x * (1 + lifts[j] + (change if i and j else 0)) for j, x in enumerate(w)])
        rest = _split(rnd, users - conv, w)
        grid.append([[y + n, y] for y, n in zip(bought, rest)])
    return grid


DECIDED = {"E-099": "posted", "E-101": "posted", "E-102": "posted", "E-105": "awaiting sign-off"}  # before the service took over
EXPORTS = {e["id"]: generate(e) for e in EXPERIMENTS}


INTERACTS = {("E-101", "E-105"): -0.30}  # the recommendations panel pushes the final button below the fold on phones


def overlaps():
    from .overlap import pairs
    return {(a["id"], b["id"]): overlap_grid(a, b, lo, days, INTERACTS.get((a["id"], b["id"]), 0.0))
            for a, b, lo, _, days in pairs([e for e in EXPERIMENTS if e["status"] == "stopped" and not e.get("ramp") and "bot_share" not in e["truth"]])}


ARCHIVE_SEED = 40


def _archive():
    """The tests of January to September: true effects drawn around a small positive mean, measured with noise."""
    names = [("Sticky header with search", "Search"), ("Trust badges under the price", "Product page"), ("One-page checkout", "Checkout"), ("Category tiles on the homepage", "Homepage"),
             ("Delivery cost shown earlier", "Cart"), ("Bigger product photos", "Product page"), ("Saved baskets", "Cart"), ("Sort by best rated", "Search"),
             ("Plan names in plain words", "Pricing"), ("Address lookup", "Checkout"), ("Video on tent pages", "Product page"), ("Local payment methods first", "Checkout"),
             ("Season guide on the homepage", "Homepage"), ("Stock level on the button", "Product page"), ("Shorter returns text", "Cart"), ("Typo-tolerant search", "Search"),
             ("Reorder from the account page", "Account"), ("Review photos", "Product page"), ("Free returns line", "Checkout"), ("Annual price shown per month", "Pricing"),
             ("Compare up to three items", "Product page"), ("Pickup points on a map", "Checkout"), ("Welcome back banner", "Homepage"), ("Gift cards in the menu", "Homepage")]
    rnd, out = random.Random(ARCHIVE_SEED), []
    for i, (name, area) in enumerate(names):
        true, se = rnd.gauss(0.014, 0.036), rnd.uniform(0.021, 0.030)
        out.append({"id": f"E-{i + 41:03d}", "name": name, "area": area, "ended": _day("2026-01-26", i * 10), "rel": rnd.gauss(true, se), "se": se, "truth": true})
    return out


ARCHIVE = _archive()


def holdout_quarters(shipped):
    """Five in a hundred visitors never get a shipped change. shipped: archive ids that went live."""
    rnd, out = random.Random(77), []
    for q, (lo, hi) in {"Q1": ("2026-01-01", "2026-03-31"), "Q2": ("2026-04-01", "2026-06-30"), "Q3": ("2026-07-01", "2026-09-30"), "Q4": ("2026-10-01", "2026-12-21")}.items():
        held = kept = got = 0
        n_h = n_s = 0
        d = dt.date(*map(int, lo.split("-")))
        while d.isoformat() <= hi:
            up = 1.0
            for t in ARCHIVE:
                if t["id"] in shipped and t["ended"] < d.isoformat():
                    up *= 1 + t["truth"]
            h, s = _binom(rnd, 16000, 0.05), 0
            s = 16000 - h
            held, kept, n_h, n_s = held + _binom(rnd, h, 0.032), kept + _binom(rnd, s, 0.032 * up), n_h + h, n_s + s
            got = up - 1
            d += dt.timedelta(days=1)
        out.append({"quarter": q, "ends": hi, "holdout": [n_h, held], "shipped": [n_s, kept], "truth": got})
    return out


TRAFFIC = {"Homepage": 9600, "Search": 6400, "Product page": 6400, "Cart": 6400, "Checkout": 6400, "Account": 3200, "Pricing": 3200}
FREEZES = [{"name": "Holiday freeze", "from": "2026-12-23", "to": "2027-01-03"}, {"name": "Winter sale", "from": "2027-02-01", "to": "2027-02-07"}]


WARY = [("Checkout", "Product page")]  # E-101 and E-105 changed each other's result


def _test(id, name, surface, start, value, share=100, mde=0.08, arms=2, **kw):
    return dict({"id": id, "name": name, "surface": surface, "start": start, "value": value, "share": share, "mde": mde, "arms": arms, "baseline": 0.032, "status": "planned"}, **kw)


# The draft calendar as the team left it: some of it can't work.
PLAN = [
    _test("P-01", "Free-shipping banner, fixed split", "Product page", "2027-01-04", 4),
    _test("P-02", "Sticky add to cart on phones", "Product page", "2027-01-11", 5),
    _test("P-03", "Reviews above the fold", "Product page", "2027-02-15", 2, share=50, mde=0.10),
    _test("P-04", "Guest checkout first", "Checkout", "2026-12-28", 5),
    _test("P-05", "Express pay buttons", "Checkout", "2027-01-18", 4, share=50, mde=0.10),
    _test("P-06", "Free-shipping progress bar", "Cart", "2027-01-04", 3),
    _test("P-07", "Filters as chips", "Search", "2027-01-05", 3, arms=3, mde=0.10),
    _test("P-08", "Gear finder on the homepage", "Homepage", "2027-01-04", 3, share=50),
]
