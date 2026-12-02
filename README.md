# Lift: an A/B test analyst that checks the stats before you ship

Lift reads experiment exports from GrowthBook, Optimizely or GA4 and decides what the result actually supports. Code does every statistic. It checks that traffic split as planned (sample ratio mismatch), that the test had the users it needed, and whether it was stopped on a good-looking day (with a peeking-safe p-value alongside). It also checks whether the lift faded after the first week, whether a "winner" survives correction for many comparisons, and whether a guardrail metric got worse. A verdict follows from fixed rules: ship, don't ship, no winner, keep running, or invalid. Claude writes the decision memo. Code checks the memo before anyone reads it: the verdict, every number, and what it must mention. The Head of Growth signs off, or overrules with a reason that is shown, and only then is the memo posted to the team's channel.

**Live demo: https://sibrahimpa1.github.io/ab-test-analyst/**

The demo is a made-up outdoor-gear store, Fernwood Outdoor, with seven experiments. Each was simulated with a known truth: a real win, a broken traffic split, a test stopped on a peek, a novelty effect that fades, a lift that comes with more refunds, a three-image test with no real winner, and one still running. Switch between Ana (analyst) and Jonah (Head of Growth) at the top right. You can:
- read each experiment like an article: the verdict, the checks, the effect with its interval, and the memo;
- drag "If you had stopped on" to see what a dashboard would have said on each day, next to what a peeking-safe test says;
- see Claude's memos that were held back, and why;
- submit, sign off or overrule with a reason, and post the memo;
- plan a test: users per variant, days at your traffic, and the power curve.

![The experiment review: the test stopped on a peek, its verdict, the checks and the day-by-day lift](docs/screenshots/peeking.png)

## What it does

- **Sample ratio mismatch.** A chi-square test of the users per variant against the planned split. If it fails, the result is invalid, however good it looks: bots, redirects and caching all bias it.
- **Sample size and power.** The users needed to see the smallest lift worth finding, compared with the users the test had.
- **Peeking.** A test stopped before its planned sample is sent back to keep running. The page shows the dashboard's p-value for every day, and an always-valid p-value from a mixture sequential test, which stays correct however often you look.
- **Novelty.** The lift in the first week is compared with the lift after it. If the later interval includes zero, the effect didn't last.
- **Many comparisons.** Every variant is compared with control on conversion and revenue per visitor, and the p-values are Holm-adjusted. A single lucky comparison can't pass as a win.
- **Guardrails.** The refund rate must not be significantly worse by more than the tolerance.
- **A verdict by rules.** The rules run in a fixed order and the first one that applies decides. The model never chooses the verdict.
- **Checked memos.** The memo must state the same verdict, and every number in it must come from the analysis. It must name what decided the verdict (the split, the refund rate, the first week), and it may not overclaim ("proves", "guaranteed"). If it fails, a plain memo written by code is used instead, and the held-back draft is shown with the reasons.
- **Sign-off.** The analyst submits; the Head of Growth signs off. Going against the analysis needs a written reason, which appears in the post, and an invalid test can't be shipped. A post is sent once, even if it is retried.
- **A planner.** Users per variant and days at your traffic for a given baseline, smallest lift, significance and power. With more than one variant, significance is adjusted.

## Run it

```bash
python -m lift demo    # every experiment's checks, verdict and memo check, then a sign-off and post
python -m lift eval    # verdicts against the planted truth, planted memo mistakes, workflow guardrails
python -m lift site    # rebuild the live demo
pip install -r requirements.txt && python -m pytest -q
```

Python 3.9+ with the standard library: every statistic is implemented in `lift/stats.py` and tested against textbook values. The tests also use Node.js, to check that the planner in the page gives the same answers as Python. No API key is needed: Claude's memos are recorded in `lift/recorded.json`. With `LIFT_LIVE=1` and `ANTHROPIC_API_KEY`, `lift/live.py` asks Claude for a memo from the analysis (never from the raw data), and the same checks apply. For real use, read the experiment export from GrowthBook's API or a GA4/BigQuery query, and post to a Slack webhook (see `.env.example`).

## How it works

| Part | File | What it decides |
|---|---|---|
| Statistics | `lift/stats.py` | Normal quantiles, chi-square, two-proportion and Welch tests, intervals, sample size, power, Holm, the mixture sequential p-value |
| Analysis | `lift/analysis.py` | The checks for one experiment, the comparisons, and the verdict by fixed rules |
| Memo | `lift/memo.py` | The memo checks, and the plain memo written by code when Claude's is held back |
| Review | `lift/review.py` | Submit, sign off or overrule with a reason, post once |
| Data | `lift/data.py` | Seven experiments simulated day by day with a known truth |
| Evals | `lift/evals.py` | Verdicts against the truth, planted memo mistakes caught, workflow guardrails |
| Planner | `web/planner.js` | The page's sample size and power; `tests/test_parity.py` requires the same results as Python |

## Design choices

- **Code decides, Claude drafts.** Statistics have right answers, so code computes them. Claude is good at explaining a result to a product team, so it writes the memo, and code checks that the memo says what the numbers say.
- **Read like a newspaper.** A growth team reads experiment results the way it reads news: the headline first, the evidence underneath. Each experiment is an article with a verdict stamp, the deck says why, and the charts follow.
- **Show the mistake, not just the rule.** The slider lets anyone see that the pricing test "won" on day five. That makes the case for patience better than a rule could.
- **Overrides are allowed, and visible.** Teams sometimes ship against the data for good reasons. Lift lets them, and records the reason where everyone sees it.

## Screenshots

| | |
|---|---|
| ![The experiment registry, with a verdict stamp on each](docs/screenshots/experiments.png) | ![A lift that comes with more refunds: don't ship](docs/screenshots/guardrail.png) |
| ![Three variants, and no winner after Holm adjustment](docs/screenshots/many-comparisons.png) | ![Planning a test: users per variant and the power curve](docs/screenshots/planner.png) |

## License

MIT, see [LICENSE](LICENSE). The store, people and experiments are made up.
