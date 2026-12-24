# Lift: an A/B test analyst that checks the stats before you ship

Lift reads experiment exports from GrowthBook, Optimizely or GA4 and decides what the result actually supports. Code does every statistic. It checks that traffic split as planned (sample ratio mismatch), that the test had the users it needed, and whether it was stopped on a good-looking day (with a peeking-safe p-value alongside). It also checks whether the lift faded after the first week, whether a "winner" survives correction for many comparisons, and whether a guardrail metric got worse. A verdict follows from fixed rules: ship, don't ship, no winner, keep running, or invalid. Claude writes the decision memo. Code checks the memo before anyone reads it: the verdict, every number, and what it must mention. The Head of Growth signs off, or overrules with a reason that is shown, and only then is the memo posted to the team's channel.

**Live demo: https://sibrahimpa1.github.io/ab-test-analyst/**

The demo is a made-up outdoor-gear store, Fernwood Outdoor, with nine experiments. Each was simulated with a known truth: a real win, an early stop on a planned look, a ramp-up that makes a losing change look like a winner, a broken traffic split, a test stopped on a peek, a novelty effect that fades, a lift that comes with more refunds, a three-image test with no real winner, and one still running. Switch between Ana (analyst) and Jonah (Head of Growth) at the top right. You can:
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
- **Planned looks.** A test can be read on set days and stopped early when it is past a boundary (Lan-DeMets, O'Brien-Fleming type). Four looks still give five false wins in a hundred, not the eleven or more that four plain p-values give.
- **Less noise.** Visits in the 28 days before the test explain part of who buys; CUPED takes that part out and narrows the interval.
- **Traffic mix.** When the split was ramped up during the test, days are compared like for like, so a busy season can't pass as a lift (Simpson's paradox).
- **Segments.** Effects by device, customer and market, corrected for how many were looked at and shrunk toward the overall effect. When the split is broken, it names the segment where users went missing.
- **Overlapping tests.** For two tests that shared visitors, whether one changed the other's effect.
- **The year.** Shipped lifts added up as claimed, and as expected once the winner's curse is taken out, next to a holdout group.
- **The calendar.** Planned tests against traffic, freezes and each other, with an automatic plan that breaks no rule. Saving over someone else's changes is refused.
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

Python 3.9+ with the standard library: every statistic is implemented in `lift/stats.py` and tested against textbook values. The tests also use Node.js, to check that the maths in the page gives the same answers as Python. No API key is needed: Claude's memos are recorded in `lift/recorded.json`. With `LIFT_LIVE=1` and `ANTHROPIC_API_KEY`, `lift/live.py` asks Claude for a memo from the analysis (never from the raw data), and the same checks apply. For real use, read the experiment export from GrowthBook's API or a GA4/BigQuery query, and post to a Slack webhook (see `.env.example`).

## The service

A review is one moment; experiments run for weeks. The service watches them while they run (`lift/service.py`, FastAPI in `lift/api.py`, SQLite through `lift/platform`):

- **A daily sync.** Every morning a job per experiment pulls yesterday's rows from GrowthBook, keyed by experiment and date, so a timeout retries without counting a day twice.
- **Split checks while it runs.** After each sync the traffic split is tested. A broken split raises an alert the same morning instead of at the end. The analyst or the Head of Growth pauses the test; when the analyst restarts it with the fix, the data before the restart is set aside.
- **A guardrail that allows looking every day.** The refund rate is checked daily with an always-valid sequential test, so looking every morning doesn't raise false alarms. When it is clearly worse, the Head of Growth is alerted and can stop the test early; the analysis runs at once and says don't ship.
- **Not read too early.** When a test reaches its planned days without the users it needs, it keeps running until it has them, and the analysis runs on its own the morning it does.
- **Sign-off, then one post.** The analyst submits, the Head of Growth signs, and the memo is posted to Slack by a job with a message id, so a retry never posts it twice.
- **Roles and audit.** Analyst, Head of Growth, product manager and admin. Every action and every refusal is written to a hash-chained audit log. Jobs, errors (retry or drop), settings and structured JSON logs are in the admin view and the API.
- **Adapters.** GrowthBook and Slack are interfaces with a mock (for the demo, tests and failure drills); a real client implements one method, `call`. Claude has a live client (`LIFT_LIVE=1`).
- **Safe to restart.** A job whose worker died is picked up again when its lease runs out. State, audit entry and follow-up job are saved in one transaction. Days missed while the service was down are caught up, and an export that isn't there yet is retried.
- **Sign-in.** A bearer token per person (`python -m lift token ana`), stored only as a hash. `X-User` is accepted only with `LIFT_TRUST_HEADER=1`, for an SSO proxy or the local demo; without either, the service doesn't start.

The demo weeks (`demo_run`): on Sat 5 Dec a cache rule serves the old cart to some mobile visitors of the delivery-date test; on Mon 7 Dec the sync flags the split, the product manager is refused the pause, the analyst pauses it and restarts it on Tue 8 Dec with those days set aside. On Wed 9 Dec the bundle-discount test shows refunds clearly up on day 7; the analyst is refused the stop, the Head of Growth stops it, signs "don't ship" and the memo is posted. The search test reaches its planned 21 days on 16 Dec short of users, keeps running, completes on 21 Dec with no winner, and its memo is posted on 22 Dec after one Slack failure and a retry.

```bash
docker compose up --build                     # the API on http://localhost:8011, for this machine only
curl -H "X-User: ana" localhost:8011/api/experiments
```

| Endpoint | Who |
|---|---|
| `GET /api/experiments`, `/api/experiments/{id}/checks`, `/api/decisions`, `/api/alerts` | everyone |
| `POST /api/experiments/{id}/pause` | analyst, Head of Growth |
| `GET /api/experiments/{id}/analysis`, `/api/overlaps`, `/api/portfolio`, `/api/plan`, `/api/design` | everyone |
| `PUT /api/plan`, `POST /api/plan/auto` | analyst, Head of Growth |
| `POST /api/experiments/{id}/restart`, `/api/decisions/{id}/submit`, `/api/decisions/{id}/withdraw` | analyst |
| `POST /api/experiments/{id}/stop`, `/api/decisions/{id}/sign` | Head of Growth |
| `POST /api/sync` | analyst, admin |
| `POST /api/errors/{job}/retry`, `/drop`, `PUT /api/settings/{key}` | admin |
| `GET /api/jobs`, `/api/errors`, `/api/audit`, `/api/logs`, `/api/integrations` | everyone |
| `GET /api/health`, `/api/ready` | no sign-in |

## How it works

| Part | File | What it decides |
|---|---|---|
| Statistics | `lift/stats.py` | Normal quantiles, chi-square, two-proportion and Welch tests, intervals, sample size, power, Holm, the mixture sequential p-value |
| Analysis | `lift/analysis.py` | The checks for one experiment, the comparisons, and the verdict by fixed rules |
| Memo | `lift/memo.py` | The memo checks, and the plain memo written by code when Claude's is held back |
| Review | `lift/review.py` | Submit, sign off or overrule with a reason, post once |
| Planned looks, segments, overlaps, the year, the calendar | `lift/sequential.py`, `segments.py`, `overlap.py`, `portfolio.py`, `schedule.py` | One question each, answered in code |
| Data | `lift/data.py` | Nine experiments simulated day by day with a known truth |
| Service | `lift/service.py`, `lift/api.py` | Daily sync, split and guardrail checks while a test runs, pause, restart, stop, sign-off and the Slack post as jobs, roles and audit |
| Evals | `lift/evals.py` | Verdicts against the truth, planted memo mistakes caught, workflow guardrails |
| Browser maths | `web/planner.js`, `web/engine.js` | Sample size, planned looks, the year and the calendar in the page; `tests/test_parity.py` requires the same results as Python |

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
