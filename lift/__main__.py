"""python -m lift demo | eval | site | token <user> | read <file.csv> [smallest lift, %]"""
import json
import sys

from . import evals
from .analysis import VERDICTS
from .memo import _p
from .review import Board


def demo():
    b = Board()
    for eid, it in b.items.items():
        a, m = it["a"], it["memo"]
        r = a["best"]["res"]
        print(f"\n{eid}  {it['e']['name']}")
        print(f"  verdict: {a['label']}  ({a['why']})")
        print(f"  best variant {a['best']['variant']}: {r['rel'] * 100:+.1f}% conversion, {_p(r['p'])}, adjusted {_p(a['best']['p_adj'])}")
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


def read(path, lift):
    from . import reader
    try:
        with open(path, encoding="utf-8", newline="") as f:
            a = reader.read(f.read(reader.MAX_CHARS + 1), mde=float(lift.rstrip("%")) / 100)
    except (OSError, ValueError) as e:
        print("The file isn't UTF-8 text." if isinstance(e, UnicodeDecodeError) else e, file=sys.stderr)
        return 1
    r = a["best"]["res"]
    print(f"{VERDICTS[a['verdict']]}. {a['why']}")
    print(f"{a['best']['variant']} against {a['variants'][0]}: {r['rel'] * 100:+.1f}% ({r['rel_ci'][0] * 100:+.1f}% to {r['rel_ci'][1] * 100:+.1f}%), adjusted {_p(a['best']['p_adj'])}")
    print(f"{a['have']:,} of {a['need']:,} users per variant, {a['days']} days. Checks that fail: " + (", ".join(c["id"] for c in a["checks"] if not c["ok"]) or "none"))
    return 0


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
    if cmd == "read" and len(argv) in (2, 3):
        return read(argv[1], argv[2] if len(argv) == 3 else "8")
    if cmd == "token" and len(argv) == 2:
        from .platform.identity import new_token
        token, h = new_token()
        print(f"Give {argv[1]} this token once; it is not stored:\n  {token}\nAdd to LIFT_TOKENS:\n  {argv[1]}={h}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
