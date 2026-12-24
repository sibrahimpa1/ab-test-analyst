"""Experiments generated with a known truth: the rules must reach it. Memos with planted
mistakes: the checks must catch them. Then the workflow's guardrails."""
import math

from . import analysis as A, data as D, memo as M, overlap, portfolio, schedule
from .data import EXPERIMENTS
from .review import Board, ReviewError

PLANTED_MEMOS = {"E-101": "a lift the analysis doesn't show", "E-103": "calls an early peek a win",
                 "E-105": "leaves out the guardrail that decided it", "E-106": "names a winner the corrected test doesn't support"}


def engine():
    """The planted patterns are found, and nothing is found where nothing was planted."""
    by = {e["id"]: A.analyse(e) for e in EXPERIMENTS}
    differs = {(i, g["dim"]) for i, a in by.items() for g in a["segments"]["groups"] if g["differs"]}
    source = {i: a["segments"]["split_source"]["level"] for i, a in by.items() if a["segments"]["split_source"]}
    p = portfolio.program(D.ARCHIVE)
    truth = math.prod(1 + t["truth"] for t in p["tests"] if t["shipped"]) - 1
    hold = portfolio.holdout(D.holdout_quarters([t["id"] for t in p["tests"] if t["shipped"]]))[-1]["res"]
    plan = schedule.autoplan(D.PLAN, D.TRAFFIC, D.FREEZES, "2026-12-22")
    return {"only_the_planted_segment_differs": differs == {("E-101", "Device")}, "split_traced_to_the_bots": source == {"E-102": "Desktop"} or source == {"E-102": "New"},
            "only_the_planted_interaction_found": {(x["a"], x["b"]) for x in overlap.analyse(EXPERIMENTS, D.overlaps()) if x["found"]} == set(D.INTERACTS),
            "early_stop_on_a_planned_look_counts": by["E-099"]["verdict"] == "ship" and by["E-103"]["verdict"] == "keep_running",
            "reversal_from_a_ramp_caught": by["E-100"]["mix"]["pooled"]["rel"] > 0 > by["E-100"]["primary"]["res"]["rel"],
            "expected_total_beats_claimed": abs(p["expected"] - truth) < abs(p["claimed"] - truth),
            "holdout_contradicts_the_claim": not portfolio.agree(p["claimed"], hold) and portfolio.agree(p["expected"], hold),
            "auto_plan_breaks_no_rule": not schedule.conflicts(plan, D.TRAFFIC, D.FREEZES, "2026-12-22")}


def run():
    verdicts = []
    for e in EXPERIMENTS:
        a = A.analyse(e)
        verdicts.append({"id": e["id"], "name": e["name"], "truth": e["truth_verdict"], "got": a["verdict"], "ok": a["verdict"] == e["truth_verdict"]})
    memos = []
    for e in EXPERIMENTS:
        r = M.review(A.analyse(e), e)
        memos.append({"id": e["id"], "planted": PLANTED_MEMOS.get(e["id"]), "held_back": r["held_back"], "problems": r["problems"],
                      "ok": r["held_back"] == (e["id"] in PLANTED_MEMOS)})
    g = {}
    b = Board()
    try:
        b.submit("E-107", "ana")
        g["running_tests_cant_be_decided"] = False
    except ReviewError:
        g["running_tests_cant_be_decided"] = True
    try:
        b.sign_off("E-101", "jonah")
        g["sign_off_needs_submission"] = False
    except ReviewError:
        g["sign_off_needs_submission"] = True
    b.submit("E-101", "ana")
    try:
        b.sign_off("E-101", "ana")
        g["only_approver_signs"] = False
    except ReviewError:
        g["only_approver_signs"] = True
    b.submit("E-106", "ana")
    try:
        b.sign_off("E-106", "jonah", "ship", "looks nice")
        g["override_needs_a_reason"] = False
    except ReviewError:
        g["override_needs_a_reason"] = True
    b.submit("E-102", "ana")
    try:
        b.sign_off("E-102", "jonah", "ship", "We believe the banner works anyway for our customers.")
        g["invalid_test_cant_ship"] = False
    except ReviewError:
        g["invalid_test_cant_ship"] = True
    try:
        b.publish("E-101", "ana")
        g["no_post_before_sign_off"] = False
    except ReviewError:
        g["no_post_before_sign_off"] = True
    b.sign_off("E-101", "jonah")
    b.publish("E-101", "ana")
    b.items["E-101"]["state"] = "signed"
    b.publish("E-101", "ana")
    g["post_is_idempotent"] = len(b.slack.posts) == 1
    b.sign_off("E-106", "jonah", "ship", "Brand team wants Summit for the winter campaign regardless of the test.")
    b.publish("E-106", "ana")
    g["override_is_visible_in_post"] = "differs from the analysis" in b.slack.posts[-1]["text"]
    g["held_back_memo_never_posted"] = all("Summit is the winner" not in p["text"] for p in b.slack.posts)
    found = engine()
    ok = all(found.values()) and all(v["ok"] for v in verdicts) and all(m["ok"] for m in memos) and all(g.values())
    return {"verdicts": verdicts, "memos": memos, "guards": g, "engine": found, "ok": ok}
