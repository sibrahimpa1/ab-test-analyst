"""A test read from a file: the same verdicts as the desk, the same answer in Python and in the browser, and a plain refusal for a file that can't be read."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from lift import analysis as A, reader as R, service as S
from lift.data import EXPERIMENTS

from .test_edges import client, play
from .test_parity import same

HEAD = "date,variant,users,conversions\n"
SMALL = HEAD + "".join(f"2026-12-{d:02d},{v},{u},{c}\n" for d in range(1, 9) for v, u, c in (("Control", 1000, 100), ("B", 1010, 130)))


def simulated(seed):
    """Files of every shape: shifted splits, gaps, missing rows, tiny days, up to five variants."""
    rnd, k = random.Random(seed), random.Random(seed).choice([2, 2, 2, 3, 5])
    names = ["Control", "Übergröße, neu", "カート", "D \"x\"", "__proto__"][:k]
    rnd.shuffle(names)
    lift, base, size, out = [rnd.choice([0, 0, 0.1, -0.1, 0.3]) for _ in names], rnd.choice([0.02, 0.1, 0.4]), rnd.choice([12, 400, 9000]), []
    for d in range(rnd.choice([1, 6, 9, 15, 28])):
        tilt = rnd.choice([1, 1, 5]) if seed % 4 == 0 else 1
        for i, v in enumerate(names):
            if rnd.random() < 0.03:
                continue
            n = int(size * rnd.uniform(0.7, 1.3) * (tilt if i else 1))
            c = min(n, sum(rnd.random() < base * (1 + lift[i]) * (1 + (tilt > 1) * 0.3) for _ in range(n)) if n < 1000 else int(n * base * (1 + lift[i]) * rnd.uniform(0.9, 1.1)))
            out.append(f'2026-{10 + (d + 1) // 28:02d}-{(d + 1) % 28 + 1:02d},"' + v.replace('"', '""') + f'",{n},{c}')
    rnd.shuffle(out)
    return HEAD + "\n".join(out)


BAD = {
    "": "The file is empty.",
    "\n \n": "The file is empty.",
    "a,b\n1,2": "No date column. The first line must name date, variant, users and conversions.",
    "date,variant,sessions,conversions\n": "No users column. The first line must name date, variant, users and conversions.",
    "date,day,variant,users,conversions\n": "Two columns could be date. Keep one.",
    HEAD: "The file needs at least two variants.",
    HEAD + "2026-12-01,A,10,1": "The file needs at least two variants.",
    HEAD + "01/12/2026,A,10,1": "Line 2: write the date as 2026-12-01.",
    HEAD + "2026-02-30,A,10,1": "Line 2: write the date as 2026-12-01.",
    HEAD + "Total,,10,1": "Line 2: write the date as 2026-12-01.",
    HEAD + "\n2026-12-01,A,10": "Line 3: 3 values, but the first line names 4.",
    HEAD + "2026-12-01,A,1,234,1": "Line 2: 5 values, but the first line names 4.",
    HEAD + "2026-12-01,A,-10,1": "Line 2: users must be a whole number.",
    HEAD + "2026-12-01,A,10,1.5": "Line 2: conversions must be a whole number.",
    HEAD + "2026-12-01,A,1e9,1": "Line 2: users must be a whole number.",
    HEAD + "2026-12-01,A,٣٤,1": "Line 2: users must be a whole number.",
    HEAD + "2026-12-01,,10,1": "Line 2: the variant needs a name of up to 60 characters.",
    HEAD + "2026-12-01," + "x" * 61 + ",10,1": "Line 2: the variant needs a name of up to 60 characters.",
    HEAD + "2026-12-01,A,10,11": "Line 2: more conversions than users. Count each user once.",
    HEAD + "2026-12-01,A,10,1\n2026-12-01,A,10,1": "Line 3: a second row for this day and variant. Add them up first.",
    HEAD + "2026-12-01,A,10,0\n2026-12-01,B,10,1": "No conversions in A, so there is no rate to compare with.",
    HEAD + "2026-12-01,A,10,1\n2026-12-01,B,0,0": "No users in B.",
    HEAD + "2026-12-01,A,10,10\n2026-12-01,B,10,1": "That lift would take conversion past 100%. Choose a smaller one.",
    HEAD + '2026-12-01,"A,10,1\n2026-12-02,B,10,1': "Line 2: a quote is never closed.",
    HEAD + "".join(f"2026-12-01,{v},10,1\n" for v in "ABCDEF"): "The file has 6 variants; 5 is the most.",
    HEAD + "x" * 50_001: "That file is too long. It needs one row per day and variant.",
}
OPTIONS = [[SMALL, "Z", 0.08, None], [SMALL, "B", 0.08, None], [SMALL, None, 0.001, None], [SMALL, None, 2, None], [SMALL, None, 0.3, [50, 50]], [SMALL, None, 0.3, [90, 10]], [SMALL, None, 0.3, [1]], [SMALL, None, 0.3, [1, 0]]]
CASES = [[t, None, 0.08, None] for t in BAD] + OPTIONS + [[x["csv"], None, 0.08, None] for x in R.examples()] + [[simulated(i), None, random.Random(i).choice([0.05, 0.1, 0.5]), None] for i in range(80)]


def answer(case):
    try:
        return R.read(*case)
    except ValueError as e:
        return {"error": str(e)}


def test_the_browser_gives_the_same_answer(tmp_path):
    if not shutil.which("node"):
        pytest.skip("needs node")
    (tmp_path / "c.json").write_text(json.dumps(CASES))
    run = subprocess.run(["node", str(Path(__file__).parent / "reader.js"), str(tmp_path / "c.json"), str(tmp_path / "o.json")], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    mine = [answer(c) for c in CASES]
    for case, a, b in zip(CASES, mine, json.loads((tmp_path / "o.json").read_text())):
        same(json.loads(json.dumps(a)), b)
    read = [a for a in mine if "error" not in a]
    assert {a["verdict"] for a in read} >= {"ship", "dont_ship", "no_win", "keep_running", "invalid"}  # the files cover every rule
    assert any(a["mix"] and a["mix"]["moved"] for a in read) and any(a["novelty"] for a in read)


@pytest.mark.parametrize("text", BAD, ids=range(len(BAD)))
def test_a_file_that_cannot_be_read_says_which_line_and_why(text):
    assert answer([text]) == {"error": BAD[text]}


def test_the_examples_get_the_verdict_the_desk_gave():
    for x in R.examples():
        e = next(e for e in EXPERIMENTS if e["id"] == x["file"][:5])
        assert R.read(x["csv"])["verdict"] == A.analyse(e)["verdict"] == e["truth_verdict"], x["name"]


@pytest.mark.parametrize("change", [
    lambda t: "\ufeff" + t, lambda t: t.replace("\n", "\r\n"), lambda t: t.replace(",", ";"), lambda t: t.replace(",", "\t"), lambda t: t + "\n\n",
    lambda t: t.replace("date,variant,users,conversions", "Day , Variation,Unique visitors,Orders"), lambda t: t.replace(",1000,", ',"1,000",'), lambda t: t.replace(",1000,", ",1000.0,"),
    lambda t: t.replace("-01,", "-01T00:00:00Z,"), lambda t: HEAD + "".join(sorted(t.splitlines(True)[1:], reverse=True))])
def test_files_from_other_tools_read_the_same(change):
    a, b = R.read(SMALL), R.read(change(SMALL))
    assert b["variants"] == ["Control", "B"] and a == b


def test_a_win_that_only_the_totals_show_is_not_a_win():
    """The variant got its users on the good days. The totals say +67%; on any one day it changed nothing."""
    days = [(9000, 1000, 0.05), (1000, 9000, 0.15)] * 5
    a = R.read(HEAD + "".join(f"2026-12-{i + 1:02d},Control,{c},{round(c * p)}\n2026-12-{i + 1:02d},B,{t},{round(t * p)}\n" for i, (c, t, p) in enumerate(days)))
    assert a["mix"]["pooled"]["rel"] > 0.5 and a["mix"]["moved"]
    assert abs(a["best"]["res"]["rel"]) < 1e-9 and a["verdict"] == "no_win"


def test_plenty_of_users_in_a_few_days_is_told_to_finish_the_week():
    a = R.read(SMALL.replace("1000,100", "9000,900").replace("1010,130", "9010,1130").split("2026-12-06")[0])
    assert a["verdict"] == "keep_running" and a["have"] >= a["need"] and a["why"] == R.SHORT and a["more_days"] == 2


def test_the_service_reads_a_file():
    c, h = client(S.demo_run()), {"X-User": "mei"}
    r = c.post("/api/read", json={"csv": SMALL, "mde": 0.3, "split": [50, 50]}, headers=h)
    assert r.status_code == 200 and r.json()["variants"] == ["Control", "B"]
    r = c.post("/api/read", json={"csv": HEAD + "2026-12-01,A,10,11"}, headers=h)
    assert r.status_code == 422 and r.json()["detail"].startswith("Line 2: more conversions")
    assert c.post("/api/read", json={"csv": SMALL}).status_code == 401
    assert c.post("/api/read", json={"csv": "x" * 80_000}, headers=h).status_code == 413
    for bad in ({"mde": "NaN"}, {"mde": 5}, {"split": ["a", 1]}, {"control": "nobody"}, {"extra": 1}):
        assert c.post("/api/read", json={"csv": SMALL, **bad}, headers=h).status_code == 422, bad


def test_the_page_reads_a_pasted_file_and_shows_names_as_text():
    nasty = SMALL.replace("B,", "<img src=x onerror=alert(1)>,")
    view = play(["go", "#read"], ["submit", "paste", "", {"csv": nasty}])["views"][-1]
    assert "&lt;img src=x" in view and "<img" not in view
    assert "Line 2: more conversions than users" in play(["go", "#read"], ["submit", "paste", "", {"csv": HEAD + "2026-12-01,A,10,11"}])["views"][-1]
