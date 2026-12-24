"""Everything the page shows, in one object: the static demo saves it into site/index.html, the
service sends it from /api/page. Both come from a Service, so the page has one shape to draw."""
import functools

from . import analysis as A, data as D, evals, memo as M
from .platform import logs
from .service import USERS, fmt, safety_stop

SERVICE_ITEMS = ("E-107", "E-108", "E-109")
HIDE = ("truth", "truth_verdict", "bug", "seed")


def public(e):
    return {k: v for k, v in e.items() if k not in HIDE}


def daily(e, rows):
    out = {}
    for r in rows:
        out.setdefault(r["date"], {})[r["variant"]] = r
    return [{"date": d, "users": [out[d][v]["users"] if v in out[d] else 0 for v in e["variants"]]} for d in sorted(out)]


@functools.lru_cache(maxsize=None)
def finished():
    """The analysis of tests that ended before the service took over. It can't change."""
    out = []
    for e in D.EXPERIMENTS:
        if e["id"] not in SERVICE_ITEMS:
            a = A.analyse(e)
            out.append((public(e), a, M.review(a, e), daily(e, D.EXPORTS[e["id"]])))
    return out


@functools.lru_cache(maxsize=None)
def proof():
    return evals.run()


def plain(r):
    return dict({k: v for k, v in r.items() if not k.startswith("_")}, status=r.get("_status")) if r else None


def items(svc):
    out = []
    for e, a, memo, days in finished():
        out.append({"e": e, "a": a, "memo": memo, "daily": days, "decision": plain(svc.s.get("decision", e["id"])), "exp": None, "checks": []})
    for eid in SERVICE_ITEMS:
        x, d, checks = svc.s.get("exp", eid), svc.s.get("decision", eid), svc.checks(eid)
        if x is None:
            continue
        early = str((d or {}).get("reason", "")).startswith("stopped")
        e, a = svc.analysis(eid, "stopped" if d else None)
        memo = None
        if early and any(g["harmed"] for g in a["guardrails"]):
            safety_stop(a)
        if d:
            a = dict(a, verdict=d["verdict"], label=d["label"], why=d["why"])
            memo = {"use": d["memo"], "held_back": d["held_back"], "problems": d["problems"], "draft": d.get("draft")}
        out.append({"e": public(e), "a": a, "memo": memo, "daily": daily(e, svc.window(eid)), "decision": plain(d), "exp": plain(x),
                    "checks": [{k: c.get(k) for k in ("date", "day", "users", "srm_p", "g_rel", "g_p", "g_seq_p")} for c in checks]})
    return out


def jobs(svc):
    every, kinds, errors = svc.jobs.list(limit=500), {}, {}
    for l in logs.RECENT:
        if l.get("msg") == "job failed":
            errors.setdefault(l.get("job"), l.get("error"))
    for j in every:
        k = kinds.setdefault(j["kind"], {"kind": j["kind"], "done": 0, "retried": 0, "waiting": 0, "dead": 0})
        k["done"] += j["status"] == "done"
        k["retried"] += j["attempts"] > 1
        k["waiting"] += j["status"] in ("queued", "retry", "running")
        k["dead"] += j["status"] == "dead"
    return {"counts": svc.jobs.counts(), "kinds": sorted(kinds.values(), key=lambda k: k["kind"]),
            "failures": [{"id": j["id"], "kind": j["kind"], "what": j["payload"].get("exp"), "status": j["status"], "attempts": j["attempts"], "at": fmt(j["created_at"]),
                          "error": str(j.get("last_error") or errors.get(j["id"]) or "")[:300]} for j in every if j["status"] == "dead" or j["id"] in errors]}


def payload(svc, user=None):
    p = svc.portfolio()
    return {"live": user is not None, "user": user, "today": svc.plan()["today"], "company": D.COMPANY, "users": USERS, "roles": svc.roles.matrix(), "verdicts": A.VERDICTS,
            "settings": D.SETTINGS, "service": {k: svc.s.setting(k) for k in ("sync_hour", "srm_p", "guardrail_alpha", "guardrail_tolerance", "channel")},
            "items": items(svc), "alerts": [plain(a) for a in svc.s.list("alert", limit=None)], "overlaps": svc.overlaps(),
            "archive": [{k: v for k, v in t.items() if k != "truth"} for t in D.ARCHIVE], "holdout": p["holdout"], "plan": svc.plan(), "evals": proof(),
            "jobs": jobs(svc), "verify": svc.audit.verify(), "integrations": svc.integrations(),
            "audit": [{"at": fmt(e["at"]), "actor": e["actor"], "action": e["action"], "target": e.get("target"), "detail": e.get("detail"), "hash": e["hash"][:10]}
                      for e in svc.audit.entries(limit=120)]}
