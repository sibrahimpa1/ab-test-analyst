"""Builds site/index.html, one self-contained file: the page, and the data the service would send it.
Every statistic, check, verdict and memo check in it comes from the same Python the tests run."""
import base64
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
APP = ("icons", "core", "charts", "desk", "experiment", "calendar", "portfolio", "plan", "read", "admin", "app")  # one script, in this order


def tidy(x):
    """Floats to 8 significant digits, so the page is byte-identical on every platform's maths library."""
    if isinstance(x, float):
        return float(f"{x:.8g}")
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [tidy(v) for v in x]
    return x


def render(data=None):
    """(html, content security policy). Without data the page asks the service for it."""
    app = "(function () {\n\"use strict\";\n" + "\n".join((WEB / f"{n}.js").read_text() for n in APP) + "\n})();"
    text = "null" if data is None else json.dumps(tidy(data), separators=(",", ":"), ensure_ascii=False, default=float).replace("</", "<\\/")
    html = (WEB / "index.html").read_text()
    font = base64.b64encode((WEB / "fonts" / "inter.woff2").read_bytes()).decode()
    for key, val in (("/*CSS*/", (WEB / "style.css").read_text().replace("fonts/inter.woff2", f"data:font/woff2;base64,{font}")), ("/*DATA*/", f"window.LIFT = {text};"),
                     ("/*PLANNER*/", (WEB / "planner.js").read_text()), ("/*ENGINE*/", (WEB / "engine.js").read_text()), ("/*READER*/", (WEB / "reader.js").read_text()), ("/*APP*/", app)):
        html = html.replace(key, val)
    scripts = [base64.b64encode(hashlib.sha256(m.encode()).digest()).decode() for m in re.findall(r"<script>(.*?)</script>", html, re.S)]
    csp = ("default-src 'none'; script-src " + " ".join(f"'sha256-{h}'" for h in scripts) + "; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'; form-action 'none'" +
           ("; connect-src 'self'" if data is None else ""))
    html = html.replace("<!--CSP-->", f'<meta http-equiv="Content-Security-Policy" content="{csp}">')
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=\"http", html), "the page must be self-contained"
    return html, csp


def build(out=ROOT / "site" / "index.html"):
    from .page import payload
    from .platform import logs
    from .service import demo_run
    logs.RECENT.clear()
    svc = demo_run()
    Path(out).parent.mkdir(exist_ok=True)
    Path(out).write_text(render(payload(svc))[0])
    return str(Path(out).relative_to(ROOT))
