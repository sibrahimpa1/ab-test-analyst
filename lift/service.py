"""The service around the analyst: daily exports, live health checks on running experiments,
analysis when a test reaches its planned sample, sign-off and the memo posted once, as background
jobs with roles and a hash-chained audit log.

- Every morning a job per running experiment pulls yesterday's rows from the experimentation
  platform, keyed by experiment and date, so a retry never counts a day twice. A platform timeout
  retries with backoff.
- After each sync, code checks the experiment while it runs: the traffic split (a broken split
  makes every result unreadable, so it alerts at once and recommends pausing) and the guardrail
  metric with an always-valid sequential test, so a harmful change can be stopped early without
  the false alarms that checking a normal p-value every day gives.
- When an experiment reaches its planned duration, the analysis runs on its own, the verdict and a
  checked memo are queued for the analyst, and the Head of Growth signs off. The memo is posted to
  the team channel by its own job, once.
"""
from __future__ import annotations

import calendar
import copy
import logging
import os
import math
import re
import time

from . import analysis as A, data as D, live, memo as M, overlap, portfolio, schedule, segments, sequential, stats as S
from .platform.adapters import Mock
from .platform.audit import Audit
from .platform.auth import Forbidden, Roles
from .platform.jobs import Jobs
from .platform.store import Conflict, Store

log = logging.getLogger("lift")

USERS = {"ana": {"name": "Ana Ruiz", "role": "Analyst"}, "jonah": {"name": "Jonah Park", "role": "Head of Growth"},
         "mei": {"name": "Mei Tanaka", "role": "Product manager"}, "rosa": {"name": "Rosa Lind", "role": "Admin"}}
PERMISSIONS = {
    "experiment.pause": ["Analyst", "Head of Growth"], "experiment.restart": ["Analyst"], "experiment.stop": ["Head of Growth"],
    "decision.submit": ["Analyst"], "plan.edit": ["Analyst", "Head of Growth"], "decision.sign": ["Head of Growth"], "sync.run": ["Analyst", "Admin"],
    "errors.manage": ["Admin"], "settings.edit": ["Admin"], "read": ["Analyst", "Head of Growth", "Product manager", "Admin"],
}
DEFAULT_SETTINGS = {"sync_hour": 6, "srm_p": 0.001, "guardrail_alpha": 0.05, "guardrail_tau2": 0.0009,
                    "guardrail_tolerance": 0.10, "channel": "#growth-experiments"}
ENV = {"GrowthBook": ["GROWTHBOOK_API_HOST", "GROWTHBOOK_SECRET_KEY"], "Slack": ["SLACK_BOT_TOKEN"], "Memo model": ["ANTHROPIC_API_KEY"]}

# Experiments that run during the demo month. E-107 is the one already in the registry, still running.
LIVE = [
    {"id": "E-108", "name": "Delivery date estimate in the cart", "area": "Cart", "owner": "ana", "start": "2026-12-01",
     "hypothesis": "Showing when an order will arrive removes a reason to hesitate at the cart.",
     "variants": ["Control", "Delivery estimate"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 21, "traffic": 6400, "looks": [7, 14, 21],
     "truth": {"lift": [0.0, 0.04]}, "days": 30, "status": "running", "guardrail": "refund_rate", "seed": 31,
     "bug": {"from": 4, "to": 6, "lost": 0.12, "what": "a cache rule served the old cart to 12% of the variant's mobile visitors, who were counted as never arriving"}},
    {"id": "E-109", "name": "Tent and sleeping bag bundle discount", "area": "Product page", "owner": "ana", "start": "2026-12-02",
     "hypothesis": "A bundle price sells more complete setups.",
     "variants": ["Control", "Bundle"], "weights": [1, 1], "baseline": 0.032, "mde": 0.08, "planned_days": 21, "traffic": 6400,
     "truth": {"lift": [0.0, 0.04], "refund_lift": 0.8}, "days": 30, "status": "running", "guardrail": "refund_rate", "seed": 24},
]


def _number(lo, hi):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise ValueError(f"must be a number from {lo} to {hi}")
        return v
    return check


def _hour(v):
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 23:
        raise ValueError("must be a whole hour from 0 to 23")
    return v


def _channel(v):
    if not isinstance(v, str) or not re.fullmatch(r"#[a-z0-9_-]{1,80}", v):
        raise ValueError("must be a channel name such as #growth")
    return v


def _planned(t):
    """One planned test as typed by a person or sent by a client: only known fields, each in range."""
    def whole(k, lo, hi):
        v = t.get(k)
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f"{k} must be a whole number from {lo} to {hi}")
        return v
    if not isinstance(t, dict) or not re.fullmatch(r"P-[0-9]{2,4}", str(t.get("id"))):
        raise ValueError("a planned test needs an id such as P-09")
    name = " ".join(str(t.get("name") or "").split())
    if not 3 <= len(name) <= 120:
        raise ValueError("a test needs a name of 3 to 120 characters")
    if t.get("surface") not in D.TRAFFIC:
        raise ValueError("unknown surface")
    try:
        start = schedule.iso(schedule.day(str(t.get("start"))))
    except (ValueError, TypeError):
        raise ValueError("start must be a date such as 2027-01-04") from None
    if not "2020-01-01" <= start <= "2099-12-31":
        raise ValueError("start is out of range")
    out = {"id": t["id"], "name": name, "surface": t["surface"], "start": start, "value": whole("value", 1, 5), "share": whole("share", 10, 100), "arms": whole("arms", 2, 5),
            "mde": _number(0.01, 1)(t.get("mde")), "baseline": _number(0.001, 0.9)(t.get("baseline")), "status": "planned", "pinned": t.get("pinned") is True}
    if t.get("days") is not None:  # set by the planner, which knows about looks and earlier visits
        out["days"] = whole("days", 14, 364)
    return out


SETTING_CHECKS = {"sync_hour": _hour, "srm_p": _number(1e-6, 0.05), "guardrail_alpha": _number(0.001, 0.2), "guardrail_tau2": _number(1e-6, 1),
                  "guardrail_tolerance": _number(0, 1), "channel": _channel}
DECISIONS = [k for k in A.VERDICTS if k != "running"]


def slack_text(s):
    """Slack reads <...> as links and mentions, so a test named "<!channel>" would ping everyone."""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _reason(text, words=1):
    text = " ".join(str(text or "").split())
    if len(text.split()) < words:
        raise ValueError("give a reason" if words == 1 else "going against the analysis needs a reason of at least a sentence")
    if len(text) > 1000:
        raise ValueError("keep the reason under 1,000 characters")
    return text


def fmt(ts):
    t = time.gmtime(ts)
    return f"{time.strftime('%a', t)} {t.tm_mday} {time.strftime('%b', t)} {t.tm_hour:02d}:{t.tm_min:02d}"


def iso(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def next_day(date):
    return iso(calendar.timegm(time.strptime(date, "%Y-%m-%d")) + 86400)


def short(date):
    y, m, d = map(int, date.split("-"))
    return f"{d} {time.strftime('%b', time.gmtime(calendar.timegm((y, m, d, 0, 0, 0))))}"


def platform_rows():
    """Every row the experimentation platform will ever report for the running experiments."""
    out = {}
    e7 = dict(next(e for e in D.EXPERIMENTS if e["id"] == "E-107"), days=30)
    out["E-107"] = D.generate(e7)
    for e in LIVE:
        D.SEEDS[e["id"]] = e["seed"]
        rows = D.generate(e)
        bug = e.get("bug")
        if bug:
            for r in rows:
                k = (calendar.timegm(time.strptime(r["date"], "%Y-%m-%d")) - calendar.timegm(time.strptime(e["start"], "%Y-%m-%d"))) // 86400
                if r["variant"] != e["variants"][0] and bug["from"] <= k <= bug["to"]:
                    keep = 1 - bug["lost"]
                    lost = r["users"] - int(r["users"] * keep)
                    gone = r["conversions"] - int(r["conversions"] * keep)
                    for dim in r["seg"].values():  # they were all on phones; the other segments lose their share
                        part = {"Mobile": 1.0, "Desktop": 0.0} if "Mobile" in dim else {k: u / r["users"] for k, (u, _) in dim.items()}
                        for k in dim:
                            dim[k] = [dim[k][0] - round(lost * part[k]), dim[k][1] - round(gone * part[k])]
                    for f in ("pre", "pre_sq", "pre_conv", "pre_rev"):
                        r[f] = round(r[f] * keep, 2)
                    for f in ("users", "conversions", "add_to_cart", "refunds"):
                        r[f] = int(r[f] * keep)
                    r["revenue"], r["revenue_sq"] = round(r["revenue"] * keep, 2), round(r["revenue_sq"] * keep, 2)
        out[e["id"]] = rows
    return out


def safety_stop(a):
    """Stopping on the refund alert is not a peek at a good-looking result, so the check doesn't say it was."""
    for c in a["checks"]:
        if c["id"] == "peeking":
            c.update(ok=True, text=f"Stopped on day {a['days']} on the refund alert, which allows for looking every day.", detail={"safety": True})


class Service:
    def __init__(self, store=None, adapters=None, rows=None):
        self.s = store or Store()
        self.audit = Audit(self.s)
        self.jobs = Jobs(self.s, self.audit, base_delay=300)
        self.roles = Roles(USERS, PERMISSIONS)
        self.adapters = adapters or {k: Mock(k) for k in ENV}
        self.source = rows or platform_rows()
        self.experiments = {e["id"]: copy.deepcopy(e) for e in D.EXPERIMENTS + LIVE}
        for k, v in DEFAULT_SETTINGS.items():
            if self.s.setting(k) is None:
                self.s.set_setting(k, v)
        for eid in self.source:
            if self.s.get("exp", eid) is None:
                e = self.experiments[eid]
                self.s.put("exp", eid, {"id": eid, "name": e["name"], "start": e["start"], "window_start": e["start"], "planned_days": e["planned_days"],
                                        "restarts": 0}, status="running")
        self.jobs.handler("export.sync")(lambda p, j: self._sync(p))
        self.jobs.handler("analysis.run")(lambda p, j: self._analyse(p))
        self.jobs.handler("memo.post")(lambda p, j: self._post(p))
        self.jobs.handler("notify")(lambda p, j: self.adapters["Slack"].call("post", channel=p.get("channel") or self.s.setting("channel"), text=slack_text(p["text"])))

    def _require(self, user, perm):
        try:
            return self.roles.require(user, perm)
        except Forbidden as e:
            self.audit.record(user, "refused", perm, {"why": str(e)}, USERS.get(user, {}).get("role"))
            raise

    def _role(self, user):
        return USERS[user]["role"] if user in USERS else None

    def notify(self, text, key):
        self.jobs.enqueue("notify", {"text": text}, key=key)

    def _save(self, coll, rec, status):
        self.s.put(coll, rec["id"], {k: v for k, v in rec.items() if not k.startswith("_")}, status=status, expect_version=rec.get("_version"))

    # ---------------------------------------------------------------- daily sync and live checks
    def sync_all(self, user=None):
        if user is not None:
            self._require(user, "sync.run")
        yesterday = iso(self.s.clock() - 86400)
        out = []
        for x in self.s.list("exp", status="running", limit=None):
            for day in self._missing_days(x, yesterday):
                out.append(self.jobs.enqueue("export.sync", {"exp": x["id"], "date": day}, key=f"sync:{x['id']}:{day}")["id"])
        return out

    def _missing_days(self, x, yesterday):
        """Yesterday, plus any day since the last sync that a stopped service missed. Nothing from before a restart."""
        seen = [c["date"] for c in self.checks(x["id"])]
        if yesterday < x["window_start"]:
            return []
        if not seen:  # the first sync also reads the days before it: see _sync
            return [yesterday]
        day, out = max(next_day(max(seen)), x["window_start"]), []
        while day < yesterday:
            out.append(day)
            day = next_day(day)
        return out + [yesterday]

    def rows(self, eid):
        return self.s.list("row", limit=None, prefix=f"{eid}:")

    def checks(self, eid):
        return sorted(self.s.list("check", limit=None, prefix=f"{eid}:"), key=lambda c: c["date"])

    def window(self, eid):
        x = self.s.get("exp", eid)
        return [r for r in self.rows(eid) if r["date"] >= x["window_start"]]

    def _sync(self, p):
        eid, day = p["exp"], p["date"]
        if self._too_late(eid, day):
            return {"exp": eid, "skipped": day}
        rows = self._export(eid, day)
        if not rows:  # exports land late: retry with backoff, then show up in the error queue
            raise RuntimeError(f"no rows for {eid} on {day} yet")
        if not self.checks(eid):  # the test began before the service did
            have, d = {r["date"] for r in self.rows(eid)}, self.s.get("exp", eid)["window_start"]
            while d < day:
                rows, d = rows + ([] if d in have else self._export(eid, d)), next_day(d)
        with self.s.tx():  # rows, checks, alerts and their notices are saved together or not at all
            if self._too_late(eid, day):
                return {"exp": eid, "skipped": day}
            return self._record(eid, day, rows)

    def _export(self, eid, day):
        got = self.adapters["GrowthBook"].call("export", experiment=eid, date=day)
        return got if isinstance(got, list) else [r for r in self.source[eid] if r["date"] == day]

    def _too_late(self, eid, day):
        """A day that lands after the test was read, or from before its restart, must not change the result."""
        x = self.s.get("exp", eid)
        return x["_status"] not in ("running", "paused") or day < x["window_start"]

    def _numbers(self, e, win):
        """The split and the refund rate on these rows."""
        tot = A.totals(win, e["variants"])
        counts = [tot[v]["users"] for v in e["variants"]]
        srm = S.srm(counts, A.expected_split(e, win))
        return tot, counts, srm, self.guardrail(e, win)

    def _record(self, eid, day, rows):
        for r in rows:
            self.s.put("row", f"{eid}:{r['date']}:{r['variant']}", dict(r, exp=eid))
        e, x = self.experiments[eid], self.s.get("exp", eid)
        win = self.window(eid)
        days = sorted({r["date"] for r in win})
        tot, counts, srm, g = self._numbers(e, win)
        need = S.sample_size(e["baseline"], e["mde"], D.SETTINGS["alpha"], D.SETTINGS["power"])
        later = [c["date"] for c in self.checks(eid) if c["date"] > day]
        for date in [day, *later]:  # a day that landed late also changes the checks of the days after it
            upto = [r for r in win if r["date"] <= date]
            _, n, split, refunds = self._numbers(e, upto) if later else (tot, counts, srm, g)
            old = self.s.get("check", f"{eid}:{date}") or {}
            self.s.put("check", f"{eid}:{date}", {**{k: v for k, v in old.items() if not k.startswith("_")}, "id": f"{eid}:{date}", "exp": eid, "date": date,
                                                  "day": days.index(date) + 1, "users": n, "srm_p": split["p"], **refunds, "need": need, "have": min(n)})
        now = self.s.clock()
        where = segments.analyse(e, win, D.SETTINGS, A.expected_split(e, win))
        plan = A.looks(e, A.cumulative(e, win), tot, S.sample_size(e["baseline"], e["mde"], D.SETTINGS["alpha"], D.SETTINGS["power"])) if win else None
        at = next((x for x in plan["done"] if x["day"] == len(days)), None) if plan else None
        if at:
            last = {k: v for k, v in self.s.get("check", f"{eid}:{days[-1]}").items() if not k.startswith("_")}
            self.s.put("check", last["id"], dict(last, look=at))
            self.audit.record("system", "look.taken", eid, {"look": at["look"], "z": round(at["z"], 3), "bound": round(at["bound"], 3), "crossed": at["crossed"]})
            if at["crossed"]:
                key = f"look:{eid}:{x['restarts']}"
                self.s.put("alert", key, {"id": key, "exp": eid, "kind": "look", "raised_at": fmt(now), "day": len(days), **at}, status="open")
                self.notify(f"{eid} {e['name']}: past its boundary at look {at['look']} on day {len(days)} (z = {at['z']:.2f}, boundary {at['bound']:.2f}). It can be stopped and decided now.", f"alert:{key}")
        if srm["p"] < self.s.setting("srm_p") and not self.s.get("alert", f"srm:{eid}:{x['restarts']}"):
            self.s.put("alert", f"srm:{eid}:{x['restarts']}", {"id": f"srm:{eid}:{x['restarts']}", "exp": eid, "kind": "srm", "raised_at": fmt(now), "day": len(days),
                                                             "counts": counts, "expected": [round(v) for v in srm["expected"]], "p": srm["p"], "where": where and where["split_source"]}, status="open")
            self.notify(f"{eid} {e['name']}: traffic split broken on day {len(days)} ({counts[0]:,} vs {counts[1]:,}, p = {srm['p']:.1e}). "
                        "Results can't be read; pause it and find the cause.", f"alert:srm:{eid}:{x['restarts']}")
        again = f":{x['restarts']}" if x["restarts"] else ""  # after a restart the same alert can be raised again
        alarm = f"guardrail:{eid}{again}"
        if g["harmed"] and not self.s.get("alert", alarm):
            self.s.put("alert", alarm, {"id": alarm, "exp": eid, "kind": "guardrail", "raised_at": fmt(now), "day": len(days),
                                        "rel": g["g_rel"], "seq_p": g["g_seq_p"], "naive_first": g["naive_first"]}, status="open")
            self.notify(f"{eid} {e['name']}: refund rate {g['g_rel'] * 100:+.0f}% on day {len(days)}, always-valid p = {g['g_seq_p']:.3f}. "
                        "Recommend stopping now rather than at day " + str(e["planned_days"]) + ".", f"alert:{alarm}")
        have = min(counts)
        if len(days) >= x["planned_days"] and x["_status"] == "running":
            if have >= need:
                self._save("exp", dict(x, finished=day), "complete")
                self.jobs.enqueue("analysis.run", {"exp": eid, "reason": "planned sample reached"}, key=f"analysis:{eid}:{x['restarts']}")
            elif len(days) >= (x.get("extended") or {}).get("until_day", 0):  # traffic can fall after the first estimate
                more = -(-need * len(days) // max(1, have))  # days at the traffic seen so far
                self._save("exp", dict(x, extended={"at": fmt(now), "day": len(days), "have": have, "need": need, "until_day": more}), "running")
                self.notify(f"{eid} {e['name']} reached day {len(days)} of its planned {x['planned_days']} with {have:,} of the {need:,} users per variant it needs. "
                            f"It keeps running to about day {more}; reading it now would be reading noise.", f"extended:{eid}{again}" + (f":{more}" if x.get("extended") else ""))
                self.audit.record("system", "experiment.extended", eid, {"have": have, "need": need, "until_day": more})
        log.info("export synced", extra={"ctx": {"exp": eid, "date": day, "day": len(days), "srm_p": round(srm["p"], 6), "g_seq_p": round(g["g_seq_p"], 4)}})
        return {"exp": eid, "day": len(days), "srm_p": srm["p"]}

    def guardrail(self, e, rows):
        """The refund rate with a normal p-value (as a dashboard shows it) and an always-valid one."""
        days = sorted({r["date"] for r in rows})
        c, t = e["variants"][0], e["variants"][1]
        diffs, vs, naive_first, pr = [], [], None, None
        for k in range(1, len(days) + 1):
            tot = A.totals(rows, e["variants"], k)
            pr = S.proportion(tot[c]["refunds"], max(1, tot[c]["conversions"]), tot[t]["refunds"], max(1, tot[t]["conversions"]))
            diffs.append(pr["diff"])
            vs.append(pr["se"] ** 2)
            if naive_first is None and pr["p"] < 0.05 and pr["rel"] > 0:
                naive_first = k
        seq = S.msprt_p(diffs, vs, self.s.setting("guardrail_tau2")) if diffs else 1.0
        rel = pr["rel"] if pr else 0.0
        harmed = seq < self.s.setting("guardrail_alpha") and rel > self.s.setting("guardrail_tolerance")
        return {"g_rel": rel, "g_p": pr["p"] if pr else 1.0, "g_seq_p": seq, "harmed": harmed, "naive_first": naive_first}

    # ---------------------------------------------------------------- actions on a running experiment
    def _running(self, eid, states, why):
        x = self.s.get("exp", eid)
        if x is None:
            raise KeyError(eid)
        if x["_status"] not in states:
            raise ValueError(why)
        return x

    # Each action calls the platform first, then saves the state, the audit entry and the follow-up
    # job in one transaction, after checking that nobody else moved the experiment in the meantime.
    def pause(self, user, eid, reason):
        self._require(user, "experiment.pause")
        only = (("running",), "only a running experiment can be paused")
        self._running(eid, *only)
        reason = _reason(reason)
        self.adapters["GrowthBook"].call("pause", experiment=eid)
        with self.s.tx():
            x = self._running(eid, *only)
            self._save("exp", dict(x, paused_at=fmt(self.s.clock()), paused_by=user, pause_reason=reason), "paused")
            self.audit.record(user, "experiment.paused", eid, {"why": reason}, self._role(user))

    def restart(self, user, eid, fix):
        """After the cause is fixed: data before the restart is set aside and the planned duration starts again."""
        self._require(user, "experiment.restart")
        only = (("paused",), "pause it first")
        self._running(eid, *only)
        fix = _reason(fix)
        self.adapters["GrowthBook"].call("restart", experiment=eid)
        with self.s.tx():
            x = self._running(eid, *only)
            today = iso(self.s.clock())
            for a in self.s.list("alert", status="open", limit=None):
                if a["exp"] == eid:  # every alert was about the days now set aside
                    self._save("alert", dict(a, resolved_at=fmt(self.s.clock()), resolution=fix), "resolved")
            self._save("exp", dict(x, window_start=today, restarts=x["restarts"] + 1, restarted_at=fmt(self.s.clock()), fix=fix, extended=None, set_aside=len({r["date"] for r in self.window(eid)})), "running")
            self.audit.record(user, "experiment.restarted", eid, {"why": fix, "from": today}, self._role(user))

    def stop(self, user, eid, reason):
        self._require(user, "experiment.stop")
        only = (("running", "paused"), "already finished")
        self._running(eid, *only)
        reason = _reason(reason)
        self.adapters["GrowthBook"].call("stop", experiment=eid)
        with self.s.tx():
            x = self._running(eid, *only)
            self._save("exp", dict(x, stopped_at=fmt(self.s.clock()), stopped_by=user, stop_reason=reason), "stopped")
            mine = [a for a in self.s.list("alert", status="open", limit=None) if a["exp"] == eid]
            why = "stopped on a guardrail" if any(a["kind"] == "guardrail" for a in mine) else "stopped early"
            for a in mine:
                self._save("alert", dict(a, resolved_at=fmt(self.s.clock()), resolution=f"stopped by {USERS[user]['name']}"), "resolved")
            self.audit.record(user, "experiment.stopped", eid, {"why": reason}, self._role(user))
            self.jobs.enqueue("analysis.run", {"exp": eid, "reason": why}, key=f"analysis:{eid}:stop")

    # ---------------------------------------------------------------- analysis and decision
    def analysis(self, eid, status=None):
        """The analysis of an experiment on its current window. status: read it as if it were stopped now."""
        x = self.s.get("exp", eid)
        if x is None:
            return self._finished(eid)
        e = dict(self.experiments[eid], status=status or ("running" if x["_status"] in ("running", "paused") else "stopped"))
        win = self.window(eid)
        e["days"], e["start"] = len({r["date"] for r in win}), x["window_start"]
        if not win:
            return e, A.unread(e)
        return e, A.analyse(e, win, settings=dict(D.SETTINGS, guardrail_tolerance=self._tolerance(eid)))

    def _finished(self, eid):
        """A test that ended before the service took over."""
        from .page import finished
        for e, a, _, _ in finished():
            if e["id"] == eid:
                return e, a
        raise KeyError(eid)

    def _tolerance(self, eid):
        """The tolerance a decided test was read with. Changing the setting later must not rewrite its checks."""
        t = (self.s.get("decision", eid) or {}).get("tolerance")
        return self.s.setting("guardrail_tolerance") if t is None else t

    def _analyse(self, p):
        eid = p["exp"]
        done = self.s.get("decision", eid)
        if done is not None:  # the job ran before and its worker died: never reset a decision already in review
            return {"exp": eid, "verdict": done["verdict"]}
        e, a = self.analysis(eid, "stopped")
        if p["reason"].startswith("stopped") and any(g["harmed"] for g in a["guardrails"]):
            safety_stop(a)
            a["verdict"], a["label"] = "dont_ship", A.VERDICTS["dont_ship"]
            a["why"] = ("Stopped early because the refund rate rose past the tolerance. The always-valid test allows stopping "
                        "as soon as it is sure, so nobody had to wait for the planned sample to keep losing money.")
        self.adapters["Memo model"].call("memo", experiment=eid, verdict=a["verdict"])
        rec = self._decision(e, a, M.review(a, e, self._draft(a, e), samples=os.environ.get("LIFT_LIVE") != "1"), p["reason"])
        with self.s.tx():
            self.s.put("decision", eid, rec, status="awaiting analyst")
            self.notify(f"{eid} {e['name']} is ready to read: {a['label']}. {a['why']}", f"ready:{eid}")
        log.info("analysis done", extra={"ctx": {"exp": eid, "verdict": a["verdict"]}})
        return {"exp": eid, "verdict": a["verdict"]}

    def _decision(self, e, a, memo, reason):
        eid = e["id"]
        return {"id": eid, "name": e["name"], "verdict": a["verdict"], "label": a["label"], "why": a["why"],
               "reason": reason, "tolerance": self.s.setting("guardrail_tolerance") if self.s.get("exp", eid) else None, "days": e["days"], "rel": a["primary"]["res"]["rel"], "ci": a["primary"]["res"]["rel_ci"],
               "p": a["primary"]["res"]["p"], "checks": [{"name": c["name"], "ok": c["ok"], "text": c["text"]} for c in a["checks"]],
               "memo": memo["use"], "held_back": memo["held_back"], "problems": memo["problems"], "draft": memo["draft"] if memo["held_back"] else None,
               "analysed_at": fmt(self.s.clock())}

    def load_finished(self):
        """Tests that ended before the service took over: read once, and waiting for a decision unless one was made then."""
        from .page import finished
        for e, a, memo, days in finished():
            if self.s.get("decision", e["id"]) is not None:
                continue
            end = calendar.timegm(time.strptime(days[-1]["date"], "%Y-%m-%d")) + 86400
            rec = dict(self._decision(e, a, memo, "planned sample reached"), analysed_at=fmt(end + 6 * 3600))
            state = D.DECIDED.get(e["id"], "awaiting analyst")
            if state != "awaiting analyst":
                rec.update(submitted_by="ana", submitted_at=fmt(end + 10 * 3600))
            if state == "posted":
                rec.update(decision=a["verdict"], signed_by="jonah", signed_at=fmt(end + 14 * 3600), override=False, override_reason="", posted_at=fmt(end + 14 * 3600 + 60))
            self.s.put("decision", e["id"], rec, status=state)

    def _draft(self, a, e):
        """Claude's memo in live mode. If the model is down the decision still goes out, with the code-written memo."""
        if os.environ.get("LIFT_LIVE") != "1" or not a["days"]:
            return None
        try:
            return live.write_memo(a, e)
        except Exception as err:  # noqa: BLE001
            log.warning("no draft", extra={"ctx": {"exp": e["id"], "error": f"{type(err).__name__}: {err}"[:300]}})
            return None

    def withdraw(self, user, eid):
        """The analyst takes a submission back before anyone has signed it."""
        self._require(user, "decision.submit")
        with self.s.tx():
            d = self.s.get("decision", eid)
            if d is None or d["_status"] != "awaiting sign-off":
                raise ValueError("already signed, or never submitted")
            self._save("decision", dict(d, submitted_by=None, submitted_at=None), "awaiting analyst")
            self.audit.record(user, "decision.withdrawn", eid, {"verdict": d["verdict"]}, self._role(user))

    def submit(self, user, eid):
        self._require(user, "decision.submit")
        with self.s.tx():
            d = self.s.get("decision", eid)
            if d is None or d["_status"] != "awaiting analyst":
                raise ValueError("nothing to submit")
            self._save("decision", dict(d, submitted_by=user, submitted_at=fmt(self.s.clock())), "awaiting sign-off")
            self.audit.record(user, "decision.submitted", eid, {"verdict": d["verdict"]}, self._role(user))

    def sign(self, user, eid, decision=None, reason=""):
        self._require(user, "decision.sign")
        with self.s.tx():
            d = self.s.get("decision", eid)
            if d is None or d["_status"] != "awaiting sign-off":
                raise ValueError("the analyst hasn't submitted this yet")
            decision = decision or d["verdict"]
            if decision not in DECISIONS:
                raise ValueError("unknown decision; use one of " + ", ".join(DECISIONS))
            if decision != d["verdict"]:
                reason = _reason(reason, words=5)
            if d["verdict"] == "invalid" and decision == "ship":
                raise ValueError("an invalid test can't be shipped on its result")
            self._save("decision", dict(d, decision=decision, signed_by=user, signed_at=fmt(self.s.clock()), override=decision != d["verdict"], override_reason=reason), "signed")
            self.audit.record(user, "decision.signed", eid, {"decision": decision, "override": decision != d["verdict"]}, self._role(user))
            self.jobs.enqueue("memo.post", {"exp": eid}, key=f"memo:{eid}:{decision}")

    def _post(self, p):
        d = self.s.get("decision", p["exp"])
        if d["_status"] == "posted":
            return {"exp": p["exp"]}
        m = d["memo"]
        text = f"*{A.VERDICTS[d['decision']]}* · {d['name']}\n{m['body']}"
        if d["override"]:
            text += f"\n_Decision differs from the analysis ({d['label']}). {USERS[d['signed_by']]['name']}: {d['override_reason']}_"
        self.adapters["Slack"].call("post", channel=self.s.setting("channel"), text=slack_text(text), client_msg_id=f"memo-{p['exp']}-{d['decision']}")
        self._save("decision", dict(d, posted_at=fmt(self.s.clock())), "posted")
        return {"exp": p["exp"]}

    # ---------------------------------------------------------------- the year and the calendar
    def portfolio(self, alpha=0.05):
        """alpha is a what-if: the total if only tests with p under it had shipped. The holdout measured what did ship."""
        if not 0.0001 <= alpha <= 0.5:
            raise ValueError("alpha must be between 0.0001 and 0.5")
        archive = [{k: v for k, v in t.items() if k != "truth"} for t in D.ARCHIVE]
        live_ids = [t["id"] for t in portfolio.program(archive)["tests"] if t["shipped"]]
        return dict(portfolio.program(archive, alpha), holdout=portfolio.holdout(D.holdout_quarters(live_ids)))

    def overlaps(self):
        return overlap.analyse(D.EXPERIMENTS, D.overlaps())

    def design(self, baseline, mde, looks=1, alpha=0.05, power=0.8):
        if baseline * (1 + mde) >= 1:
            raise ValueError("that lift would take conversion past 100%")
        d, n = sequential.design(looks, alpha, power), S.sample_size(baseline, mde, alpha, power)
        return dict(d, users=n, at_most=math.ceil(n * d["inflation"]), on_average=math.ceil(n * d["average"]))

    def running_tests(self):
        """Tests already in the field, as fixed blocks for the calendar."""
        out = []
        for x in self.s.list("exp", limit=None):
            if x["_status"] in ("running", "paused"):
                e = self.experiments[x["id"]]
                out.append({"id": x["id"], "name": e["name"], "surface": e["area"], "start": x["window_start"], "value": 0, "share": 100, "mde": e["mde"], "arms": len(e["variants"]),
                            "baseline": e["baseline"], "status": "running", "days": max(x["planned_days"], (x.get("extended") or {}).get("until_day", 0))})
        return out

    def plan(self):
        p = self.s.get("plan", "main") or {"tests": D.PLAN, "_version": 0}
        tests, today = self.running_tests() + p["tests"], iso(self.s.clock())
        return {"version": p["_version"], "today": today, "tests": tests, "traffic": D.TRAFFIC, "freezes": D.FREEZES, "wary": D.WARY,
                "conflicts": schedule.conflicts(tests, D.TRAFFIC, D.FREEZES, today, D.WARY)}

    def save_plan(self, user, tests, version):
        """Saves only over the version the person was looking at, so two planners can't erase each other's moves."""
        self._require(user, "plan.edit")
        clean = [_planned(t) for t in tests]
        if len(clean) > 60 or len({t["id"] for t in clean}) != len(clean):
            raise ValueError("a plan holds up to 60 tests, each with its own id")
        with self.s.tx():
            now = self.s.get("plan", "main")
            if version != (now["_version"] if now else 0):
                raise Conflict("plan")
            self.s.put("plan", "main", {"tests": clean})
            self.audit.record(user, "plan.saved", "plan", {"tests": len(clean), "version": version + 1}, self._role(user))
        return self.plan()

    def auto_plan(self, user, tests=None):
        """A proposal, not a change: nothing is saved until someone saves it."""
        self._require(user, "plan.edit")
        now = self.plan()
        mine = self.running_tests() + ([_planned(t) for t in tests] if tests is not None else [t for t in now["tests"] if t["status"] == "planned"])
        if len(mine) > 60:
            raise ValueError("a plan holds up to 60 tests")
        out = schedule.autoplan(mine, D.TRAFFIC, D.FREEZES, now["today"])
        return {"tests": out, "conflicts": schedule.conflicts(out, D.TRAFFIC, D.FREEZES, now["today"], D.WARY)}

    # ---------------------------------------------------------------- admin
    def error_action(self, user, job_id, what):
        self._require(user, "errors.manage")
        if self.jobs.get(job_id) is None:
            raise KeyError(job_id)
        if not (self.jobs.retry if what == "retry" else self.jobs.drop)(job_id, user):
            raise ValueError("only a failed job can be retried" if what == "retry" else "that job already ran")

    def update_setting(self, user, k, v):
        self._require(user, "settings.edit")
        if k not in DEFAULT_SETTINGS:
            raise KeyError(k)
        v = SETTING_CHECKS[k](v)
        old = self.s.setting(k)
        self.s.set_setting(k, v)
        self.audit.record(user, "setting.changed", f"setting:{k}", {"from": old, "to": v}, self._role(user))

    def integrations(self):
        return [dict(a.status(), env=ENV[k]) for k, a in self.adapters.items()]


# ---------------------------------------------------------------- the demo weeks
T0 = calendar.timegm((2026, 12, 3, 6, 0, 0))  # Thursday 3 December, 06:00
END = calendar.timegm((2026, 12, 22, 12, 0, 0))


def at(d, h, m=0):
    return calendar.timegm((2026, 12, d, h, m, 0))


def demo_run(store=None):
    """Three weeks with a fake clock. Each morning at 06:00 yesterday's rows are synced for every
    running experiment (the platform times out once on Sat 5 Dec and the job retries).
    E-108's split breaks on its fifth day: the sync on Mon 7 Dec raises the alert, Ana pauses it
    (Mei, the product manager, can't), the cache rule is fixed and Ana restarts it on Tue 8 Dec with
    the broken days set aside. E-109's refund rate climbs: the always-valid test crosses on its
    seventh day, Wed 9 Dec, Jonah stops it, the analysis says don't ship and the memo is posted
    after sign-off. E-107 reaches its planned 21 days on Wed 16 Dec without the users it
    needs, so it runs on instead of being read (on day 25 a dashboard would have shown p = 0.04);
    on day 26 it has them, the analysis runs on its own and finds no winner, Ana submits on Tue 22
    Dec, Jonah signs, and the memo is posted (Slack fails once and the job retries)."""
    from .platform import logs
    logs.setup()
    clock = [float(T0)]
    adapters = {k: Mock(k) for k in ENV}
    store = store or Store()
    store.clock = lambda: clock[0]
    svc = Service(store, adapters)
    # rows the platform already holds from before the demo
    for eid, rows in svc.source.items():
        for r in rows:
            if r["date"] < "2026-12-02":
                svc.s.put("row", f"{eid}:{r['date']}:{r['variant']}", dict(r, exp=eid))

    def attempt(fn, *a):
        try:
            return fn(*a)
        except (Forbidden, ValueError, KeyError) as e:
            log.info("refused", extra={"ctx": {"action": fn.__name__, "why": str(e)}})

    def until(ts):
        while clock[0] < ts:
            svc.jobs.run_due()
            clock[0] += 60
        svc.jobs.run_due()

    for d in range(3, 23):
        until(at(d, 6))
        if d == 5:
            adapters["GrowthBook"].fail_next(1, TimeoutError("GrowthBook API: read timed out after 30s"))
        svc.sync_all()
        if d == 7:
            until(at(7, 9, 10))
            attempt(svc.pause, "mei", "E-108", "Split looks off.")
            svc.pause("ana", "E-108", "Traffic split broken since 5 Dec; results can't be read until the cause is found.")
        if d == 8:
            until(at(8, 11))
            svc.restart("ana", "E-108", LIVE[0]["bug"]["what"].capitalize() + "; the cache rule was fixed on 8 Dec.")
        if d == 9:
            until(at(9, 9, 30))
            attempt(svc.stop, "ana", "E-109", "Refunds are up.")
            svc.stop("jonah", "E-109", "Refund rate is clearly up; no need to wait 21 days to lose more money.")
            until(at(9, 10, 30))
            svc.submit("ana", "E-109")
            attempt(svc.sign, "ana", "E-109")
            until(at(9, 11))
            svc.sign("jonah", "E-109")
        if d == 22:
            until(at(22, 10))
            svc.submit("ana", "E-107")
            until(at(22, 11))
            adapters["Slack"].fail_next(1, ConnectionError("Slack API: 500 internal_error"))
            svc.sign("jonah", "E-107")
            attempt(svc.update_setting, "jonah", "guardrail_tolerance", 0.2)
    until(END)
    svc.load_finished()
    svc.update_setting("rosa", "channel", "#growth")
    return svc
