"""Builds site/index.html. Every statistic, check, verdict and memo check in the page comes
from the same Python the tests run; web/planner.js computes only the planner, and
tests/test_parity.py keeps it identical to lift/stats.py."""
import base64
import hashlib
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


def svc_payload():
    """The weeks run on the service (lift/service.py demo_run), for the Monitoring and Admin pages."""
    from .platform import logs
    from .service import USERS as SUSERS, demo_run, fmt
    logs.RECENT.clear()
    svc = demo_run()
    jobs = sorted(svc.jobs.list(limit=500), key=lambda j: j["id"])
    errs = {}
    for l in logs.RECENT:
        if l.get("msg") == "job failed" and l.get("job") not in errs:
            errs[l["job"]] = l.get("error")
    kinds = {}
    for j in jobs:
        k = kinds.setdefault(j["kind"], {"kind": j["kind"], "done": 0, "retried": 0})
        k["done"] += j["status"] == "done"
        k["retried"] += j["attempts"] > 1
    clean = lambda r: dict({k: v for k, v in r.items() if not k.startswith("_")}, status=r.get("_status"))  # noqa: E731
    exps = []
    for x in svc.s.list("exp"):
        e = svc.experiments[x["id"]]
        checks = sorted((c for c in svc.s.list("check", limit=2000) if c["exp"] == x["id"]), key=lambda c: c["date"])
        exps.append(dict(clean(x), variants=e["variants"], hypothesis=e["hypothesis"], area=e["area"],
                         checks=[{k: c.get(k) for k in ("date", "day", "users", "srm_p", "g_rel", "g_p", "g_seq_p", "have", "need")} for c in checks]))
    return {"users": SUSERS, "experiments": exps, "alerts": [clean(a) for a in svc.s.list("alert")],
            "decisions": [clean(d) for d in svc.s.list("decision")], "counts": svc.jobs.counts(), "kinds": list(kinds.values()),
            "notable": [{"id": j["id"], "kind": j["kind"], "what": j["payload"].get("exp"), "attempts": j["attempts"], "error": errs[j["id"]],
                         "at": fmt(j["created_at"])} for j in jobs if j["id"] in errs],
            "roles": svc.roles.matrix(), "integrations": svc.integrations(), "verify": svc.audit.verify(),
            "audit": [{"at": fmt(e["at"]), "actor": e["actor"], "action": e["action"], "target": e.get("target"), "detail": e.get("detail"),
                       "hash": e["hash"][:10]} for e in svc.audit.entries(limit=500)],
            "settings": {k: svc.s.setting(k) for k in ("sync_hour", "srm_p", "guardrail_alpha", "guardrail_tolerance", "channel")},
            "logs": [{k: v for k, v in l.items() if k != "ts"} for l in list(logs.RECENT)]}


def payload():
    items = []
    for e in EXPERIMENTS:
        a = A.analyse(e)
        items.append({"e": {k: v for k, v in e.items() if k not in ("truth", "truth_verdict")}, "a": a, "memo": M.review(a, e), "daily": daily(e)})
    return {"company": COMPANY, "people": PEOPLE, "settings": SETTINGS, "today": TODAY, "verdicts": A.VERDICTS, "items": items, "evals": evals.run(), "svc": svc_payload()}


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
                     ("/*PLANNER*/", (WEB / "planner.js").read_text()), ("/*ENGINE*/", (WEB / "engine.js").read_text()), ("/*APP*/", (WEB / "app.js").read_text())):
        html = html.replace(key, val)
    scripts = [base64.b64encode(hashlib.sha256(m.encode()).digest()).decode() for m in re.findall(r"<script>(.*?)</script>", html, re.S)]
    csp = ("default-src 'none'; script-src " + " ".join(f"'sha256-{h}'" for h in scripts) +
           "; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'")
    html = html.replace("<!--CSP-->", f'<meta http-equiv="Content-Security-Policy" content="{csp}">')
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=\"http", html), "the demo page must be self-contained"
    Path(out).parent.mkdir(exist_ok=True)
    Path(out).write_text(html)
    return str(Path(out).relative_to(ROOT))
