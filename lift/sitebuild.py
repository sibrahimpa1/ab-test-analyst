"""Builds site/index.html. Every statistic, check, verdict and memo check in the page comes
from the same Python the tests run; web/planner.js computes only the planner, and
tests/test_parity.py keeps it identical to lift/stats.py."""
import json
import re
from pathlib import Path

from . import analysis as A, evals, memo as M
from .data import COMPANY, EXPERIMENTS, EXPORTS, PEOPLE, SETTINGS, TODAY

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def daily(e):
    out = {}
    for r in EXPORTS[e["id"]]:
        out.setdefault(r["date"], {})[r["variant"]] = {"users": r["users"], "conversions": r["conversions"]}
    return [{"date": d, "v": out[d]} for d in sorted(out)]


def payload():
    items = []
    for e in EXPERIMENTS:
        a = A.analyse(e)
        items.append({"e": {k: v for k, v in e.items() if k not in ("truth", "truth_verdict")}, "a": a, "memo": M.review(a, e), "daily": daily(e)})
    return {"company": COMPANY, "people": PEOPLE, "settings": SETTINGS, "today": TODAY, "verdicts": A.VERDICTS, "items": items, "evals": evals.run()}


def tidy(x):
    """Floats to 8 significant digits, so the page is byte-identical on every platform's maths library."""
    if isinstance(x, float):
        return float(f"{x:.8g}")
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [tidy(v) for v in x]
    return x


def build(out=ROOT / "site" / "index.html"):
    html = (WEB / "index.html").read_text()
    data = json.dumps(tidy(payload()), separators=(",", ":"), ensure_ascii=False, default=float).replace("</", "<\\/")
    for key, val in (("/*CSS*/", (WEB / "style.css").read_text()), ("/*DATA*/", "window.LIFT = " + data + ";"),
                     ("/*PLANNER*/", (WEB / "planner.js").read_text()), ("/*APP*/", (WEB / "app.js").read_text())):
        html = html.replace(key, val)
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=\"http", html), "the demo page must be self-contained"
    Path(out).parent.mkdir(exist_ok=True)
    Path(out).write_text(html)
    return str(Path(out).relative_to(ROOT))
