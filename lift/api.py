"""The service API (FastAPI). Every route except /api/health and /api/ready needs a caller:
a bearer token (LIFT_TOKENS), or X-User when LIFT_TRUST_HEADER=1 behind an SSO proxy.

    LIFT_SERVICE=1 LIFT_TOKENS="ana=<sha256>" uvicorn lift.api:app --port 8000

    GET  /                                       the page; it signs in and reads /api/page
    GET  /api/experiments                        every running and finished experiment with its state
    GET  /api/experiments/{id}/checks            the daily checks: split, users against the plan, guardrail
    POST /api/experiments/{id}/pause {reason}    analyst or Head of Growth
    POST /api/experiments/{id}/restart {fix}     analyst; data before the restart is set aside
    POST /api/experiments/{id}/stop {reason}     Head of Growth; the analysis runs at once
    GET  /api/decisions, /api/alerts
    POST /api/decisions/{id}/submit              analyst
    POST /api/decisions/{id}/sign {decision, reason}   Head of Growth; an override needs a reason
    POST /api/decisions/{id}/withdraw            analyst, before anyone has signed
    GET  /api/experiments/{id}/analysis          checks, looks, segments and verdict on today's data
    GET  /api/overlaps, /api/portfolio?alpha=    interactions between tests; the year, claimed and expected
    GET  /api/plan, PUT /api/plan {tests, version}, POST /api/plan/auto    the calendar and its conflicts
    GET  /api/design?baseline=&mde=&looks=       sample size and boundaries for a test with planned looks
    POST /api/read {csv, control, mde, split}    a verdict on a test from a file; nothing is stored
    POST /api/sync, /api/worker/run              analyst or admin; both also run on their own
    GET  /api/jobs, /api/errors, /api/audit, /api/logs, /api/integrations
    POST /api/errors/{job}/retry|drop, PUT /api/settings/{key}
"""
from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from typing import Any, Optional

try:
    from fastapi import Depends, FastAPI, HTTPException, Query, Request
    from fastapi.responses import HTMLResponse, JSONResponse
    from pydantic import BaseModel, ConfigDict, Field
except ImportError:  # pragma: no cover
    FastAPI = None
    BaseModel = object

from .platform.auth import Forbidden
from .platform.identity import TrustedHeader, Tokens, Unauthenticated
from .platform.store import Conflict
from . import reader
from .page import payload
from .service import END, USERS, Service, demo_run
from .sitebuild import render, tidy

log = logging.getLogger("lift.api")
MAX_BODY = 64 * 1024
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
}

if FastAPI:
    class Body(BaseModel):
        model_config = ConfigDict(extra="forbid")

    class Act(Body):
        reason: str = Field("", max_length=1000)
        fix: str = Field("", max_length=1000)

    class Sign(Body):
        decision: Optional[str] = Field(None, max_length=40)
        reason: str = Field("", max_length=1000)

    class Plan(Body):
        tests: list = Field(max_length=60)
        version: int = Field(ge=0)

    class Draft(Body):
        tests: Optional[list] = Field(None, max_length=60)

    class File(Body):
        csv: str = Field(max_length=reader.MAX_CHARS)
        control: Optional[str] = Field(None, max_length=60)
        mde: float = Field(0.08, ge=0.005, le=1)
        split: Optional[list] = Field(None, max_length=reader.MAX_VARIANTS)

    class Setting(Body):
        value: Any


class Limits:
    """Refuses a body over the limit, counted as it arrives (Content-Length can lie), and adds the security headers."""

    def __init__(self, app, max_body=MAX_BODY):
        self.app, self.max_body = app, max_body

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def out(message):
            if message["type"] == "http.response.start":
                have = {k.lower() for k, _ in message["headers"]}
                message["headers"] = list(message["headers"]) + [(k.lower().encode(), v.encode()) for k, v in HEADERS.items() if k.lower().encode() not in have]
            await send(message)

        # a page on another site can't act through the browser of someone who is signed in here
        site = dict(scope["headers"]).get(b"sec-fetch-site", b"same-origin")
        if scope["method"] not in ("GET", "HEAD") and site not in (b"same-origin", b"none"):
            return await JSONResponse({"detail": "Cross-site request refused."}, 403)(scope, receive, out)

        body, more = b"", scope["method"] not in ("GET", "HEAD")
        while more:
            m = await receive()
            if m["type"] == "http.disconnect":
                return
            body += m.get("body", b"")
            more = m.get("more_body", False)
            if len(body) > self.max_body:
                return await JSONResponse({"detail": "Request too large."}, 413)(scope, receive, out)
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, out)


class Worker(threading.Thread):
    """Runs due jobs, and each morning after sync_hour queues the sync. Stops between jobs on shutdown."""

    def __init__(self, svc, every=5.0):
        super().__init__(daemon=True, name="lift-worker")
        self.svc, self.every, self.stopping, self.beat = svc, every, threading.Event(), 0.0

    def tick(self):
        if time.gmtime(self.svc.s.clock()).tm_hour >= self.svc.s.setting("sync_hour"):
            self.svc.sync_all()  # keyed by experiment and day, so asking again queues nothing twice
        while not self.stopping.is_set() and self.svc.jobs.run_due(limit=1):
            pass
        self.beat = time.time()

    def run(self):
        while not self.stopping.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - the worker outlives any one failure
                log.exception("worker tick failed")
            self.stopping.wait(self.every)


def make_app(svc, auth, worker=None, demo=False):
    from .platform.logs import RECENT

    @contextlib.asynccontextmanager
    async def life(_):
        if worker:
            worker.start()
        yield
        if worker:
            worker.stopping.set()
            worker.join(timeout=30)

    app = FastAPI(title="Lift", version="3.0", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Limits)

    def caller(request: Request) -> str:
        return auth.user(request.headers)

    def fail(code):
        return lambda _, e: JSONResponse({"detail": str(e.args[0]) if e.args else "Not found."}, code)

    app.add_exception_handler(Unauthenticated, fail(401))
    app.add_exception_handler(Forbidden, fail(403))
    app.add_exception_handler(ValueError, fail(409))
    app.add_exception_handler(KeyError, lambda _, e: JSONResponse({"detail": "Not found."}, 404))
    app.add_exception_handler(Conflict, lambda _, e: JSONResponse({"detail": "Someone else changed this first. Reload and try again."}, 409))

    def upstream(_, e):
        log.error("upstream failed", extra={"ctx": {"error": f"{type(e).__name__}: {e}"}})
        return JSONResponse({"detail": "The experimentation platform didn't answer. Nothing was changed."}, 502)

    app.add_exception_handler(ConnectionError, upstream)
    app.add_exception_handler(TimeoutError, upstream)

    def may(perm):
        def check(user: str = Depends(caller)) -> str:
            svc.roles.require(user, perm)
            return user
        return Depends(check)

    shell, csp = render()

    @app.get("/", response_class=HTMLResponse)
    def page():
        """The page itself holds no data, so it needs no sign-in; it asks /api/page."""
        return HTMLResponse(shell, headers={"Content-Security-Policy": csp + "; frame-ancestors 'none'"})

    @app.get("/api/signin")
    def signin():
        if demo:
            return {"mode": "demo", "people": list(USERS)}
        return {"mode": "token" if isinstance(auth, Tokens) else "proxy"}

    @app.get("/api/page")
    def page_data(user: str = may("read")):
        return tidy(payload(svc, user))

    @app.get("/api/experiments")
    def experiments(user: str = may("read")):
        return svc.s.list("exp", limit=None)

    @app.get("/api/experiments/{eid}/checks")
    def checks(eid: str, user: str = may("read")):
        svc.analysis(eid)  # an unknown test is a 404, not an empty list
        return svc.checks(eid)

    @app.get("/api/experiments/{eid}/analysis")
    def analysis(eid: str, user: str = may("read")):
        return svc.analysis(eid)[1]

    @app.get("/api/overlaps")
    def overlaps(user: str = may("read")):
        return svc.overlaps()

    @app.get("/api/portfolio")
    def year(alpha: float = Query(0.05, ge=0.0001, le=0.5), user: str = may("read")):
        return svc.portfolio(alpha)

    @app.get("/api/plan")
    def plan(user: str = may("read")):
        return svc.plan()

    @app.put("/api/plan")
    def save_plan(body: Plan, user: str = Depends(caller)):
        return svc.save_plan(user, body.tests, body.version)

    @app.post("/api/plan/auto")
    def auto_plan(body: Draft = Draft(), user: str = Depends(caller)):
        return svc.auto_plan(user, body.tests)

    @app.get("/api/design")
    def design(baseline: float = Query(gt=0, lt=1), mde: float = Query(ge=0.005, le=1), looks: int = Query(1, ge=1, le=10), alpha: float = Query(0.05, ge=0.001, le=0.2),
               power: float = Query(0.8, ge=0.5, le=0.99), user: str = may("read")):
        return svc.design(baseline, mde, looks, alpha, power)

    @app.post("/api/read")
    def read_file(body: File, user: str = may("read")):
        try:
            return tidy(reader.read(body.csv, body.control, body.mde, body.split))
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.post("/api/experiments/{eid}/{what}")
    def act(eid: str, what: str, body: Act = Act(), user: str = may("read")):
        if what not in ("pause", "restart", "stop"):
            raise HTTPException(404, "Use pause, restart or stop.")
        getattr(svc, what)(user, eid, body.reason or body.fix)
        return svc.s.get("exp", eid)

    @app.get("/api/decisions")
    def decisions(user: str = may("read")):
        return svc.s.list("decision", limit=None)

    @app.post("/api/decisions/{eid}/submit")
    def submit(eid: str, user: str = Depends(caller)):
        svc.submit(user, eid)
        return svc.s.get("decision", eid)

    @app.post("/api/decisions/{eid}/withdraw")
    def withdraw(eid: str, user: str = Depends(caller)):
        svc.withdraw(user, eid)
        return svc.s.get("decision", eid)

    @app.post("/api/decisions/{eid}/sign")
    def sign(eid: str, body: Sign = Sign(), user: str = Depends(caller)):
        svc.sign(user, eid, body.decision, body.reason)
        return svc.s.get("decision", eid)

    @app.get("/api/alerts")
    def alerts(user: str = may("read")):
        return svc.s.list("alert", limit=None)

    @app.post("/api/sync", status_code=202)
    def sync(user: str = Depends(caller)):
        return {"jobs": svc.sync_all(user)}

    @app.post("/api/worker/run")
    def run_worker(user: str = may("sync.run")):
        return svc.jobs.run_due()

    @app.get("/api/jobs")
    def jobs(user: str = may("read")):
        return svc.jobs.list(limit=200)

    @app.get("/api/errors")
    def errors(user: str = may("read")):
        return svc.jobs.list("dead")

    @app.post("/api/errors/{job_id}/{what}")
    def error_action(job_id: int, what: str, user: str = Depends(caller)):
        if what not in ("retry", "drop"):
            raise HTTPException(404, "Use retry or drop.")
        svc.error_action(user, job_id, what)
        return svc.jobs.get(job_id)

    @app.put("/api/settings/{k}")
    def setting(k: str, body: Setting, user: str = Depends(caller)):
        svc.update_setting(user, k, body.value)
        return {"key": k, "value": svc.s.setting(k)}

    @app.get("/api/audit")
    def audit(user: str = may("read")):
        return {"entries": svc.audit.entries(limit=200), "verify": svc.audit.verify()}

    @app.get("/api/logs")
    def logs(user: str = may("read")):
        return list(RECENT)

    @app.get("/api/integrations")
    def integrations(user: str = may("read")):
        return svc.integrations()

    @app.get("/api/health")
    def health():
        """The process answers. Says nothing about the data: anyone can call this."""
        return {"ok": True}

    @app.get("/api/ready")
    def ready():
        """The database answers and the worker has run lately."""
        ok = worker is None or time.time() - worker.beat < 60 + worker.every
        try:
            svc.s.x("SELECT 1").fetchone()
        except Exception:  # noqa: BLE001
            ok = False
        return JSONResponse({"ok": ok}, 200 if ok else 503)

    return app


def auth_from_env(env=os.environ):
    if env.get("LIFT_TOKENS"):
        return Tokens.parse(env["LIFT_TOKENS"])
    if env.get("LIFT_TRUST_HEADER") == "1":
        return TrustedHeader()
    raise SystemExit("Set LIFT_TOKENS (python -m lift token <user>), or LIFT_TRUST_HEADER=1 behind a proxy that sets X-User.")


def _service():
    import sys

    from .platform.logs import setup
    from .platform.store import Store
    auth = auth_from_env()
    setup(stream=sys.stdout)
    if os.environ.get("LIFT_DEMO") == "1":  # the demo weeks in memory, on a clock that goes on from their last day
        svc, began = demo_run(), time.time()
        svc.s.clock = lambda: END + time.time() - began
        return make_app(svc, auth, Worker(svc), demo=isinstance(auth, TrustedHeader))
    svc = Service(store=Store(os.environ.get("LIFT_DB", "var/service.db")))
    svc.load_finished()
    return make_app(svc, auth, Worker(svc))


app = _service() if FastAPI and os.environ.get("LIFT_SERVICE") == "1" else None
