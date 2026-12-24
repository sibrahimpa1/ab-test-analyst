"""Decisions: the analyst submits, the Head of Growth signs off or overrides with a reason,
and only then is the memo posted to the team channel (once, even if posting is retried)."""
from . import analysis as A, memo as M
from .data import EXPERIMENTS, PEOPLE
from .service import slack_text


class ReviewError(Exception):
    pass


class MockSlack:
    def __init__(self):
        self.posts, self.seen = [], {}

    def post(self, channel, text, key):
        if key in self.seen:
            return self.seen[key]
        self.posts.append({"channel": channel, "text": text})
        self.seen[key] = len(self.posts)
        return self.seen[key]


class Board:
    def __init__(self, settings=None):
        self.slack = MockSlack()
        self.log = []
        self.items = {}
        for e in EXPERIMENTS:
            a = A.analyse(e) if settings is None else A.analyse(e, settings=settings)
            self.items[e["id"]] = {"e": e, "a": a, "memo": M.review(a, e), "state": "draft", "decision": None}

    def _who(self, user, role):
        if PEOPLE[user]["role"] != role:
            raise ReviewError(f"Only the {role} can do this.")

    def submit(self, eid, user):
        self._who(user, "analyst")
        it = self.items[eid]
        if it["a"]["verdict"] == "running":
            raise ReviewError("Still running: there is nothing to decide yet.")
        it["state"] = "submitted"
        self.log.append({"who": user, "what": f"submitted {eid}"})

    def sign_off(self, eid, user, decision=None, reason=""):
        self._who(user, "approver")
        it = self.items[eid]
        if it["state"] != "submitted":
            raise ReviewError("The analyst hasn't submitted this yet.")
        decision = decision or it["a"]["verdict"]
        if decision not in A.VERDICTS or decision == "running":
            raise ReviewError("Unknown decision.")
        if decision != it["a"]["verdict"]:
            if len(reason.split()) < 5:
                raise ReviewError("Going against the analysis needs a reason of at least a sentence; it goes into the memo.")
            if it["a"]["verdict"] == "invalid" and decision == "ship":
                raise ReviewError("An invalid test can't be shipped on its result. Fix the split and rerun.")
        it["decision"] = {"by": user, "decision": decision, "reason": reason, "override": decision != it["a"]["verdict"]}
        it["state"] = "signed"
        self.log.append({"who": user, "what": f"signed off {eid}: {A.VERDICTS[decision]}" + (" (override)" if decision != it["a"]["verdict"] else "")})

    def publish(self, eid, user):
        it = self.items[eid]
        if it["state"] != "signed":
            raise ReviewError("Sign-off comes before posting.")
        m, d = it["memo"]["use"], it["decision"]
        text = f"*{A.VERDICTS[d['decision']]}* · {it['e']['name']}\n{m['body']}"
        if d["override"]:
            text += f"\n_Decision differs from the analysis ({it['a']['label']}). {PEOPLE[d['by']]['name']}: {d['reason']}_"
        n = self.slack.post("#growth-experiments", slack_text(text), key=f"{eid}-{d['decision']}")
        it["state"] = "published"
        self.log.append({"who": user, "what": f"posted {eid} to #growth-experiments"})
        return n
