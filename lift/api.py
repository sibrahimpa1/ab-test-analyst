"""The service API (FastAPI). X-User stands in for your SSO.

    pip install "fastapi<0.130" "uvicorn<0.40"
    LIFT_SERVICE=1 LIFT_DB=var/service.db uvicorn lift.api:app --port 8000

    GET  /api/experiments                        every running and finished experiment with its state
    GET  /api/experiments/{id}/checks            the daily checks: split, users against the plan, guardrail
    POST /api/experiments/{id}/pause {reason}    analyst or Head of Growth
    POST /api/experiments/{id}/restart {fix}     analyst; data before the restart is set aside
    POST /api/experiments/{id}/stop {reason}     Head of Growth; the analysis runs at once
    GET  /api/decisions, /api/alerts
    POST /api/decisions/{id}/submit              analyst
    POST /api/decisions/{id}/sign {decision, reason}   Head of Growth; an override needs a reason
    POST /api/sync                               pull yesterday's rows now (it also runs every morning)
    GET  /api/jobs, /api/errors, /api/audit, /api/logs, /api/health
    POST /api/errors/{job}/retry|drop, PUT /api/settings/{key}, POST /api/worker/run
"""
from __future__ import annotations

import os

try:
    from fastapi import Body, FastAPI, Header, HTTPException
except ImportError:  # pragma: no cover
    FastAPI = None

from .platform.auth import Forbidden
from .service import Service


def make_app(svc):
    from .platform.logs import RECENT

    app = FastAPI(title="Lift", version="2.0")

    def guard(fn, *a):
        try:
            return fn(*a)
        except Forbidden as e:
            raise HTTPException(403, str(e))
        except (KeyError, TypeError):
            raise HTTPException(404, "Not found.")
        except ValueError as e:
            raise HTTPException(409, str(e))

    def read(who):
        guard(svc.roles.require, who, "read")

    @app.get("/api/experiments")
    def experiments(x_user: str = Header(...)):
        read(x_user)
        return svc.s.list("exp")

    @app.get("/api/experiments/{eid}/checks")
    def checks(eid: str, x_user: str = Header(...)):
        read(x_user)
        return [c for c in svc.s.list("check", limit=2000) if c["exp"] == eid]

    @app.post("/api/experiments/{eid}/{what}")
    def act(eid: str, what: str, body: dict = Body(default={}), x_user: str = Header(...)):
        if what not in ("pause", "restart", "stop"):
            raise HTTPException(404, "Use pause, restart or stop.")
        if svc.s.get("exp", eid) is None:
            raise HTTPException(404, "Not found.")
        guard(getattr(svc, what), x_user, eid, body.get("reason") or body.get("fix") or "")
        return svc.s.get("exp", eid)

    @app.get("/api/decisions")
    def decisions(x_user: str = Header(...)):
        read(x_user)
        return svc.s.list("decision")

    @app.post("/api/decisions/{eid}/submit")
    def submit(eid: str, x_user: str = Header(...)):
        guard(svc.submit, x_user, eid)
        return svc.s.get("decision", eid)

    @app.post("/api/decisions/{eid}/sign")
    def sign(eid: str, body: dict = Body(default={}), x_user: str = Header(...)):
        guard(svc.sign, x_user, eid, body.get("decision"), body.get("reason", ""))
        return svc.s.get("decision", eid)

    @app.get("/api/alerts")
    def alerts(x_user: str = Header(...)):
        read(x_user)
        return svc.s.list("alert")

    @app.post("/api/sync", status_code=202)
    def sync(x_user: str = Header(...)):
        return {"jobs": guard(svc.sync_all, x_user)}

    @app.post("/api/worker/run")
    def worker(x_user: str = Header(...)):
        read(x_user)
        return svc.jobs.run_due()

    @app.get("/api/jobs")
    def jobs(x_user: str = Header(...)):
        read(x_user)
        return svc.jobs.list(limit=200)

    @app.get("/api/errors")
    def errors(x_user: str = Header(...)):
        read(x_user)
        return svc.jobs.list("dead")

    @app.post("/api/errors/{job_id}/{what}")
    def error_action(job_id: int, what: str, x_user: str = Header(...)):
        if what not in ("retry", "drop"):
            raise HTTPException(404, "Use retry or drop.")
        guard(svc.error_action, x_user, job_id, what)
        return svc.jobs.get(job_id)

    @app.put("/api/settings/{k}")
    def setting(k: str, body: dict = Body(...), x_user: str = Header(...)):
        guard(svc.update_setting, x_user, k, body.get("value"))
        return {"key": k, "value": svc.s.setting(k)}

    @app.get("/api/audit")
    def audit(x_user: str = Header(...)):
        read(x_user)
        return {"entries": svc.audit.entries(limit=200), "verify": svc.audit.verify()}

    @app.get("/api/logs")
    def logs(x_user: str = Header(...)):
        read(x_user)
        return list(RECENT)

    @app.get("/api/health")
    def health():
        return {"ok": True, "jobs": svc.jobs.counts(), "audit": svc.audit.verify(), "integrations": svc.integrations()}

    return app


def _service():
    from .platform.logs import setup
    from .platform.store import Store
    setup()
    os.makedirs("var", exist_ok=True)
    return make_app(Service(store=Store(os.environ.get("LIFT_DB", "var/service.db"))))


app = _service() if FastAPI and os.environ.get("LIFT_SERVICE") == "1" else None
