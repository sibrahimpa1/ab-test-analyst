"""python -m lift demo | eval | site | token <user>"""
import json
import sys

from . import evals
from .analysis import VERDICTS
from .review import Board


def demo():
    b = Board()
    for eid, it in b.items.items():
        a, m = it["a"], it["memo"]
        r = a["best"]["res"]
        print(f"\n{eid}  {it['e']['name']}")
        print(f"  verdict: {a['label']}  ({a['why']})")
        print(f"  best variant {a['best']['variant']}: {r['rel'] * 100:+.1f}% conversion, p = {r['p']:.3f}, adjusted {a['best']['p_adj']:.3f}")
        for c in a["checks"]:
            print(f"   {'ok ' if c['ok'] else ' ! '} {c['name']}: {c['text']}")
        print("  memo:", "held back: " + "; ".join(m["problems"]) if m["held_back"] else "checked, " + m["draft"]["headline"])
    b.submit("E-101", "ana")
    b.sign_off("E-101", "jonah")
    b.publish("E-101", "ana")
    print("\nPosted to #growth-experiments:\n", b.slack.posts[-1]["text"])
    r = evals.run()
    print(f"\nEvals: verdicts {'all match the planted truth' if all(v['ok'] for v in r['verdicts']) else 'WRONG'}; "
          f"memos {'all planted mistakes caught' if all(m['ok'] for m in r['memos']) else 'MISSED'}; guardrails {'hold' if all(r['guards'].values()) else 'FAIL'}")
    return 0 if r["ok"] else 1


def main(argv):
    cmd = argv[0] if argv else "demo"
    if cmd == "demo":
        return demo()
    if cmd == "eval":
        r = evals.run()
        print(json.dumps(r, indent=1))
        return 0 if r["ok"] else 1
    if cmd == "site":
        from . import sitebuild
        print("wrote", sitebuild.build())
        return 0
    if cmd == "token" and len(argv) == 2:
        from .platform.identity import new_token
        token, h = new_token()
        print(f"Give {argv[1]} this token once; it is not stored:\n  {token}\nAdd to LIFT_TOKENS:\n  {argv[1]}={h}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
