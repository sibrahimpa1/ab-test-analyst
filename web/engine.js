/* Browser copies of lift/sequential.py, lift/portfolio.py and lift/schedule.py, so the planner, the
   portfolio and the calendar answer while someone drags. tests/test_parity.py runs both sides on the
   same inputs and requires the same answers. */
var LiftEngine = (function () {
  "use strict";
  var P = typeof module !== "undefined" ? require("./planner.js") : LiftPlanner, phi = P.phi, zFor = P.zFor;
  var sum = function (xs) { return xs.reduce(function (a, b) { return a + b; }, 0); };

  // ---------------------------------------------------------------- planned looks
  var POINTS = 120, ROOT = Math.sqrt(2 * Math.PI);
  function spent(t, alpha) { return 4 * (1 - phi(zFor(1 - alpha / 4) / Math.sqrt(Math.min(1, t)))); }
  function grid(c, t) {
    var edge = c * Math.sqrt(t), h = 2 * edge / POINTS, out = [];
    for (var i = 0; i <= POINTS; i++) out.push([-edge + i * h, (i === 0 || i === POINTS ? 1 : i % 2 ? 4 : 2) * h / 3]);
    return out;
  }
  function step(dens, b, dt, drift) {
    var s = Math.sqrt(dt), x, total = 0;
    if (!dens) { x = (b - drift * dt) / s; return Math.exp(-x * x / 2) / (s * ROOT); }
    for (var i = 0; i < dens.length; i++) { x = (b - dens[i][0] - drift * dt) / s; total += dens[i][1] * Math.exp(-x * x / 2); }
    return total / (s * ROOT);
  }
  function exits(dens, edge, dt, drift) {
    var s = Math.sqrt(dt), up = 0, down = 0;
    if (!dens) return [1 - phi((edge - drift * dt) / s), phi((-edge - drift * dt) / s)];
    dens.forEach(function (d) { up += d[1] * (1 - phi((edge - d[0] - drift * dt) / s)); down += d[1] * phi((-edge - d[0] - drift * dt) / s); });
    return [up, down];
  }
  function next(dens, c, t, dt, drift) { return grid(c, t).map(function (g) { return [g[0], g[1] * step(dens, g[0], dt, drift)]; }); }
  function bounds(times, alpha) {
    var out = [], dens = null, before = 0, used = 0;
    times.forEach(function (t) {
      var dt = t - before, target = spent(t, alpha) - used, lo = 0, hi = 8, c;
      for (var i = 0; i < 48; i++) { c = (lo + hi) / 2; if (sum(exits(dens, c * Math.sqrt(t), dt, 0)) > target) lo = c; else hi = c; }
      c = (lo + hi) / 2;
      out.push(c);
      dens = next(dens, c, t, dt, 0);
      before = t; used = spent(t, alpha);
    });
    return out;
  }
  function run(times, cs, drift) {
    var ups = [], stops = [], dens = null, before = 0;
    times.forEach(function (t, i) {
      var x = exits(dens, cs[i] * Math.sqrt(t), t - before, drift);
      ups.push(x[0]); stops.push(x[0] + x[1]);
      dens = next(dens, cs[i], t, t - before, drift);
      before = t;
    });
    return [ups, stops];
  }
  function design(looks, alpha, power) {
    if (looks <= 1) return { times: [1], bounds: [zFor(1 - alpha / 2)], inflation: 1, average: 1, stop_by: [power] };
    var fixed = zFor(1 - alpha / 2) + zFor(power), times = [], lo = fixed * 0.9, hi = fixed * 1.3, d;
    for (var i = 1; i <= looks; i++) times.push(i / looks);
    var cs = bounds(times, alpha);
    for (i = 0; i < 30; i++) { d = (lo + hi) / 2; if (sum(run(times, cs, d)[0]) < power) lo = d; else hi = d; }
    d = (lo + hi) / 2;
    var r = run(times, cs, d), inflation = Math.pow(d / fixed, 2), total = 0;
    var average = sum(times.map(function (t, k) { return t * r[1][k]; })) + (1 - sum(r[1]));
    return { times: times, bounds: cs, inflation: inflation, average: average * inflation, stop_by: r[0].map(function (u) { return (total += u); }) };
  }

  // ---------------------------------------------------------------- the year's tests
  function prior(tests) {
    var y = tests.map(function (t) { return t.rel; }), v = tests.map(function (t) { return t.se * t.se; });
    function fit(tau2) {
      var w = v.map(function (x) { return 1 / (x + tau2); }), m = sum(w.map(function (a, i) { return a * y[i]; })) / sum(w);
      return [m, sum(w.map(function (a, i) { return a * Math.pow(y[i] - m, 2); }))];
    }
    var lo = 0, hi = fit(0)[1] > y.length - 1 ? 0.25 : 0;
    for (var i = 0; i < 60; i++) { var mid = (lo + hi) / 2; if (fit(mid)[1] > y.length - 1) lo = mid; else hi = mid; }
    return { mean: fit((lo + hi) / 2)[0], tau: Math.sqrt((lo + hi) / 2) };
  }
  function expect(rel, se, pr) {
    var k = pr.tau * pr.tau / (pr.tau * pr.tau + se * se), m = pr.mean + k * (rel - pr.mean), sd = Math.sqrt(k) * se;
    return { rel: m, sd: sd, keep: k, not_better: sd ? phi(-m / sd) : +(m <= 0) };
  }
  function program(tests, alpha) {
    var pr = prior(tests), zc = zFor(1 - alpha / 2), claimed = 1, logm = 0, logv = 0;
    var rows = tests.map(function (t) {
      var x = expect(t.rel, t.se, pr), ship = t.rel / t.se > zc;
      if (ship) { claimed *= 1 + t.rel; logm += Math.log(1 + x.rel); logv += Math.pow(x.sd / (1 + x.rel), 2); }
      return Object.assign({}, t, { shipped: ship, expected: x.rel, sd: x.sd, not_better: x.not_better, claimed_total: claimed - 1, expected_total: Math.exp(logm) - 1 });
    });
    var s = 1.959964 * Math.sqrt(logv), won = rows.filter(function (r) { return r.shipped; });
    return { prior: pr, tests: rows, shipped: won.length, claimed: claimed - 1, expected: Math.exp(logm) - 1,
      expected_ci: [Math.exp(logm - s) - 1, Math.exp(logm + s) - 1], likely_duds: sum(won.map(function (r) { return r.not_better; })) };
  }

  // ---------------------------------------------------------------- the calendar
  var LONGEST = 56, BUDGET = 20000;
  function day(iso) { return Math.round(Date.parse(iso + "T00:00:00Z") / 864e5); }
  function iso(n) { return new Date(n * 864e5).toISOString().slice(0, 10); }
  function length(t, traffic) {
    if (t.days) return t.days;
    var need = P.sampleSize(t.baseline, t.mde, 0.05 / (t.arms - 1), 0.8);
    return Math.max(2, Math.ceil(Math.ceil(need * t.arms * 100 / (traffic[t.surface] * t.share)) / 7)) * 7;
  }
  function frozen(n, freezes) { return freezes.find(function (f) { return day(f.from) <= n && n <= day(f.to); }); }
  function spans(tests, traffic) { var o = {}; tests.forEach(function (t) { o[t.id] = [day(t.start), day(t.start) + length(t, traffic)]; }); return o; }
  function conflicts(tests, traffic, freezes, today, wary) {
    var at = spans(tests, traffic), out = [], pair = function (a, b) { return [a, b].sort().join("|"); };
    var near = {}; (wary || []).forEach(function (w) { near[pair(w[0], w[1])] = 1; });
    tests.forEach(function (t, i) {
      var a = at[t.id][0], b = at[t.id][1];
      if (t.status === "planned") {
        if (a < day(today)) out.push({ kind: "past", ids: [t.id], from: a, to: a });
        [[a, "starts"], [b, "ends"]].forEach(function (x) { var f = frozen(x[0], freezes); if (f) out.push({ kind: "freeze", ids: [t.id], from: x[0], to: x[0], what: x[1], name: f.name }); });
        if (b - a > LONGEST) out.push({ kind: "long", ids: [t.id], from: a, to: b, days: b - a });
      }
      tests.slice(i + 1).forEach(function (u) {
        var c = at[u.id][0], d = at[u.id][1];
        if (a < d && c < b && near[pair(t.surface, u.surface)]) out.push({ kind: "wary", ids: [t.id, u.id], from: Math.max(a, c), to: Math.min(b, d) });
      });
    });
    Array.from(new Set(tests.map(function (t) { return t.surface; }))).sort().forEach(function (s) {
      var here = tests.filter(function (t) { return t.surface === s; }), run = null;
      var edges = Array.from(new Set([].concat.apply([], here.map(function (t) { return at[t.id]; })))).sort(function (a, b) { return a - b; });
      for (var i = 0; i + 1 < edges.length; i++) {
        var lo = edges[i], hi = edges[i + 1], on = here.filter(function (t) { return at[t.id][0] <= lo && at[t.id][1] >= hi; });
        var total = sum(on.map(function (t) { return t.share; }));
        if (total <= 100) continue;
        if (run && run.to === lo) {
          run.to = hi; run.share = Math.max(run.share, total);
          on.forEach(function (t) { if (run.ids.indexOf(t.id) < 0) run.ids.push(t.id); });
        } else out.push(run = { kind: "traffic", ids: on.map(function (t) { return t.id; }), from: lo, to: hi, share: total, surface: s });
      }
    });
    return out;
  }
  function earliest(t, placed, traffic, freezes, first) {
    var n = length(t, traffic), after = freezes.map(function (f) { return day(f.to) + 1; });
    var tries = [first].concat(placed.map(function (p) { return p[2]; }), after, after.map(function (x) { return x - n; })).sort(function (a, b) { return a - b; });
    for (var i = 0; i < tries.length; i++) {
      var a = tries[i];
      if (a < first || frozen(a, freezes) || frozen(a + n, freezes)) continue;
      var points = [a].concat(placed.map(function (p) { return p[1]; }).filter(function (s) { return a < s && s < a + n; }));
      if (points.every(function (p) { return sum(placed.map(function (x) { return x[1] <= p && p < x[2] ? x[0] : 0; })) + t.share <= 100; })) return a;
    }
    throw new Error("no room");
  }
  function place(order, fixed, traffic, freezes, first) {
    var busy = fixed.slice(), starts = {}, cost = 0;
    order.forEach(function (t) {
      var a = earliest(t, busy, traffic, freezes, first), end = a + length(t, traffic);
      busy.push([t.share, a, end]); starts[t.id] = a; cost += t.value * (end - first);
    });
    return { starts: starts, cost: cost };
  }
  function autoplan(tests, traffic, freezes, today) {
    var first = day(today) + 1, starts = {}, moves = function (t) { return t.status === "planned" && !t.pinned; };
    var worth = function (t) { return -t.value / (length(t, traffic) * t.share); };
    Array.from(new Set(tests.map(function (t) { return t.surface; }))).forEach(function (s) {
      var here = tests.filter(function (t) { return t.surface === s; });
      var fixed = here.filter(function (t) { return !moves(t); }).map(function (t) { return [t.share, day(t.start), day(t.start) + length(t, traffic)]; });
      var order = here.filter(moves).sort(function (a, b) { return worth(a) - worth(b) || (a.id < b.id ? -1 : 1); });
      var best = place(order, fixed, traffic, freezes, first), tries = Math.floor(BUDGET / Math.max(1, order.length * order.length)), better = true;
      while (better && tries > 0) {
        better = false;
        for (var i = 0; i < order.length; i++) for (var j = i + 1; j < order.length && tries > 0; j++) {
          tries--;
          var o = order.slice(); o[i] = order[j]; o[j] = order[i];
          var p = place(o, fixed, traffic, freezes, first);
          if (p.cost < best.cost) { order = o; best = p; better = true; }
        }
      }
      Object.assign(starts, best.starts);
    });
    return tests.map(function (t) { return t.id in starts ? Object.assign({}, t, { start: iso(starts[t.id]) }) : t; });
  }
  return { bounds: bounds, design: design, program: program, expect: expect, day: day, iso: iso, length: length, spans: spans, frozen: frozen,
    conflicts: conflicts, autoplan: autoplan, earliest: earliest };
})();
if (typeof module !== "undefined") module.exports = LiftEngine;
