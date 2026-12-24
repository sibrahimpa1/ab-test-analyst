"""Every route of the built page draws. The published experiment page once threw on load, because a
second function with the same name replaced the first; only running the page catches that."""
import base64
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from lift.data import EXPERIMENTS
from lift.sitebuild import APP

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "site" / "index.html"


def draw(*routes):
    if not shutil.which("node"):
        pytest.skip("needs node")
    run = subprocess.run(["node", str(ROOT / "tests" / "render.js"), str(PAGE), *routes], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_every_route_draws():
    routes = ["#registry", "#tests", "#read", "#planner", "#rules", "#evals", "#monitor", "#admin", "#calendar", "#portfolio"] + [f"#admin/{t}" for t in ("rules", "evals", "jobs", "audit", "roles", "settings")] + [f"#exp/{e['id']}" for e in EXPERIMENTS]
    out = draw(*routes)
    assert all(len(out[r]) > 400 for r in routes)
    assert not [r for r in routes if re.search(r"\bNaN\b|undefined|\[object|Infinity", out[r])]
    assert all(out[r].count("<svg") > 10 for r in ("#registry", "#portfolio", "#exp/E-101"))


def test_no_function_is_declared_twice():
    names = [n for f in APP for n in re.findall(r"^(?:function|var) (\w+)", (ROOT / "web" / f"{f}.js").read_text(), re.M)]
    assert len(names) > 60
    assert len(names) == len(set(names))


def test_only_the_pages_own_scripts_may_run():
    html = PAGE.read_text()
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html).group(1)
    assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    for s in re.findall(r"<script>(.*?)</script>", html, re.S):
        assert base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() in csp
    assert not re.search(r"\son\w+=[\"']", html.split("window.LIFT")[0])


def test_the_page_holds_no_planted_answers():
    """Only the evals may show what was planted; the experiments and the archive may not."""
    data = json.loads(PAGE.read_text().split("window.LIFT = ")[1].split(";</script>")[0])
    assert data.pop("evals")["ok"]
    assert not re.search(r'"(truth|truth_verdict|bug|seed)":', json.dumps(data))
