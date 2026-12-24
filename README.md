# Lift

A results desk for A/B tests. Lift reads experiment exports, checks whether a result can be trusted, gives a verdict by fixed rules, and takes it through sign-off to the team's channel.

**[Live demo](https://sibrahimpa1.github.io/ab-test-analyst/)**, with a made-up outdoor-gear store and simulated tests whose true effect is known.

![The overview: what is running, what waits for a decision, and what the year added up to](docs/screenshots/overview.png)

## What it does

- **Checks.** Traffic split, sample size, early stopping, novelty, many comparisons, refund rate, visits before the test, and a traffic mix that shifted during a ramp-up (Simpson's paradox). The first rule that applies decides the verdict.
- **Your own test.** Drop in a CSV with a row per day and variant and get the same verdict: split, sample size, peeking, novelty, shifted traffic, and how many days are left. In the demo the file never leaves the browser.
- **Planned looks.** A test can stop early when it passes a boundary on a day set in advance. Any other day is a peek, and the page shows what stopping there would have claimed.
- **Less noise.** Visits before the test narrow the interval (CUPED).
- **Segments.** Effects by device, customer and market, adjusted for how many were looked at and pulled toward the overall effect. When the split breaks, it names the segment where users went missing.
- **Overlapping tests.** Whether one test changed the effect of another that ran on the same visitors.
- **Portfolio.** The year's shipped lifts as claimed and as expected after the winner's curse, next to a holdout group.
- **Calendar.** Planned tests against traffic, freezes and each other. Drag or use the arrow keys, fix one conflict or plan them all, undo, save.
- **While tests run.** A daily sync checks the split and the refund rate, raises alerts, extends a test that is short of users, and reads it when it is done.
- **Decisions.** The analyst submits, the Head of Growth signs. Going against the analysis takes a written reason that appears in the post.

| | |
|---|---|
| ![One test: its gauge, memo, decision and checks](docs/screenshots/test.png) | ![The test calendar with its conflicts](docs/screenshots/calendar.png) |
| ![The year: claimed, expected and holdout](docs/screenshots/portfolio.png) | ![The planner with four planned looks](docs/screenshots/planner.png) |
| ![A test read from a CSV: a win on day 5 that is too early to call](docs/screenshots/read.png) | ![Every test as a card](docs/screenshots/tests.png) |

## Run it

```bash
docker compose up --build        # the service with the demo weeks: http://localhost:8011
```

Or without Docker, on Python 3.9 or later:

```bash
pip install -r requirements.txt
python -m lift demo              # the whole flow in the terminal
python -m lift read my-test.csv  # a verdict on your own export
python -m lift eval              # verdicts and statistics against the planted truth
python -m lift site              # rebuild the static page
python -m pytest -q              # the page tests need Node.js
```

For your own data, create a token per person with `python -m lift token ana` and set `LIFT_TOKENS`; see [.env.example](.env.example). The endpoints are listed at the top of [lift/api.py](lift/api.py).

## How it is built

| Part | Files |
|---|---|
| Statistics, standard library only | `lift/stats.py`, `sequential.py`, `segments.py`, `overlap.py`, `portfolio.py`, `schedule.py` |
| Checks and verdict | `lift/analysis.py` |
| Reading a CSV, in Python and in the browser | `lift/reader.py`, `web/reader.js` |
| Memos and their checks | `lift/memo.py`, `live.py` |
| Service: sync, alerts, decisions, plan | `lift/service.py`, `api.py`, `platform/` (SQLite, jobs, audit, roles, sign-in) |
| Page, without a framework or a CDN | `web/`, built into one file by `lift/sitebuild.py` |

- **Code decides, a model may write.** With an API key, Claude drafts the memo. Code checks its verdict, its numbers and what it must mention; a draft that fails is held back and a plain memo is used.
- **One page, two homes.** The static demo and the service draw the same data shape. Planning maths runs in the browser too, and tests require it to match Python.
- **Every action is one transaction.** State, audit entry and follow-up job are saved together, a job whose worker died is picked up again, and a post goes out once even when it is retried.
- **Closed by default.** The service doesn't start without a sign-in method. Tokens are stored as hashes, roles are checked on the server, and the page runs only its own scripts.

## Limits

- GrowthBook and Slack are mocks behind an interface; a real client implements one method, `call`.
- The demo's memos are samples written for it, some with planted mistakes, not output of an API call. They pass through the same checks as a live draft. `LIFT_LIVE=1` with an API key asks Claude; that path is tested only with a stand-in.
- A CSV holds one metric and daily totals, so there is no refund check, no segments and no noise reduction from earlier visits. The users needed are worked out from the control group's own rate. Up to 5 variants and 400 days.
- SQLite and one worker: one service process, not a cluster.
- Planned looks cover tests with one variant against control. CUPED is shown next to the main result and doesn't change the verdict.

## License

MIT, see [LICENSE](LICENSE). The page carries the Inter typeface ([OFL](web/fonts/inter-LICENSE.txt)) and Lucide icons ([ISC](web/icons-LICENSE.txt)). The store, people and experiments are made up.
