"""The planner in the demo computes sample sizes in the browser. Same inputs, same answers as lift/stats.py."""
import itertools
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from lift import stats as S


def test_planner_matches_python():
    if not shutil.which("node"):
        pytest.skip("needs node")
    cases = [[b, m, a, pw, n, q, z] for (b, m, a, pw), n, q, z in zip(
        itertools.product((0.01, 0.032, 0.08, 0.2), (0.02, 0.05, 0.1, 0.3), (0.01, 0.05, 0.1), (0.8, 0.9)),
        itertools.cycle((1000, 25000, 80000, 400000)), itertools.cycle((0.001, 0.02, 0.5, 0.9, 0.975, 0.999)), itertools.cycle((-3.2, -1, 0, 0.7, 1.96, 4.1)))]
    with tempfile.TemporaryDirectory() as tmp:
        cin, cout = Path(tmp) / "c.json", Path(tmp) / "o.json"
        cin.write_text(json.dumps(cases))
        run = subprocess.run(["node", str(Path(__file__).parent / "parity.js"), str(cin), str(cout)], capture_output=True, text=True)
        assert run.returncode == 0, run.stderr
        got = json.loads(cout.read_text())
    for c, (n, pw, z, ph) in zip(cases, got):
        assert n == S.sample_size(c[0], c[1], c[2], c[3]), c
        assert abs(pw - S.power_at(c[0], c[1], c[4], c[2])) < 1e-9
        assert abs(z - S.z_for(c[5])) < 1e-9 and abs(ph - S.phi(c[6])) < 1e-12
