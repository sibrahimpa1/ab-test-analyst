/* Browser copy of lift/reader.py: reads a test from a CSV without sending it anywhere.
   tests/test_reader.py runs both on the same files and requires the same answers and the same errors. */
var LiftReader = (function () {
  "use strict";
  var P = typeof module !== "undefined" ? require("./planner.js") : LiftPlanner;
  var ALPHA = 0.05, POWER = 0.8, SRM_P = 0.001, TAU2 = 0.0001, WEEK = 7, MAX_CHARS = 50000, MAX_DAYS = 400, MAX_VARIANTS = 5;
  var COLUMNS = [["date", ["date", "day"]], ["variant", ["variant", "variation", "group", "arm", "bucket", "experience"]],
    ["users", ["users", "visitors", "unique_visitors", "exposures", "participants"]], ["conversions", ["conversions", "converted", "orders", "purchases", "signups"]]];
  var CONTROL = /^(control|original|baseline|a|off|0)$/i, DATE = /^(20[0-9]{2})-([0-9]{2})-([0-9]{2})(?:[T ][0-9:.Z+-]*)?$/;
  var WHOLE = /^(?:[0-9]{1,12}(?:\.0+)?|[0-9]{1,3}(?:,[0-9]{3}){1,3})$/, EDGES = /^[ \t\u00a0]+|[ \t\u00a0]+$/g;
  var sum = function (xs) { return xs.reduce(function (a, b) { return a + b; }, 0); };
  function no(text) { throw new Error(text); }
  function strip(s) { return s.replace(EDGES, ""); }

  // ---------------------------------------------------------------- the file
  function table(text) {
    var head = text.split("\n").find(strip) || "", sep = [",", ";", "\t"].reduce(function (a, b) { return head.split(b).length > head.split(a).length ? b : a; });
    var rows = [], cells = [], cell = "", quoted = false, line = 1, began = 1, n = text.length;
    for (var i = 0; i <= n; i++) {
      var ch = i < n ? text[i] : "\n";
      if (i === n && quoted) no("Line " + began + ": a quote is never closed.");
      if (quoted) {
        if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
        else if (ch === '"') quoted = false;
        else { cell += ch; if (ch === "\n") line++; }
      } else if (ch === '"' && !strip(cell)) { cell = ""; quoted = true; }
      else if (ch === sep || ch === "\n") {
        cells.push(strip(cell)); cell = "";
        if (ch === "\n") { if (cells.some(Boolean)) rows.push([began, cells]); cells = []; line++; began = line; }
      } else cell += ch;
    }
    return rows;
  }
  function whole(text, line, name) {
    if (!WHOLE.test(text)) no("Line " + line + ": " + name + " must be a whole number.");
    return +text.split(".")[0].replace(/,/g, "");
  }
  function parse(text) {
    text = text.replace(/\ufeff/g, "").replace(/\r\n?/g, "\n").normalize("NFC");
    if (Array.from(text).length > MAX_CHARS) no("That file is too long. It needs one row per day and variant.");
    var rows = table(text); if (!rows.length) no("The file is empty.");
    var names = rows[0][1].map(function (c) { return c.toLowerCase().replace(/[ _-]+/g, "_"); }), at = {}, out = [], seen = new Set(), variants = [], days = new Set();
    COLUMNS.forEach(function (c) {
      var hits = names.map(function (x, i) { return c[1].indexOf(x) < 0 ? -1 : i; }).filter(function (i) { return i >= 0; });
      if (!hits.length) no("No " + c[0] + " column. The first line must name date, variant, users and conversions.");
      if (hits.length > 1) no("Two columns could be " + c[0] + ". Keep one.");
      at[c[0]] = hits[0];
    });
    rows.slice(1).forEach(function (r) {
      var line = r[0], cells = r[1];
      if (cells.length !== names.length) no("Line " + line + ": " + cells.length + " values, but the first line names " + names.length + ".");
      var m = DATE.exec(cells[at.date]), date = m && m.slice(1, 4).join("-"), when = date ? new Date(date + "T00:00:00Z") : null;
      if (!when || isNaN(when) || when.toISOString().slice(0, 10) !== date) no("Line " + line + ": write the date as 2026-12-01.");
      var v = cells[at.variant];
      if (!v || Array.from(v).length > 60 || v.indexOf("\n") >= 0) no("Line " + line + ": the variant needs a name of up to 60 characters.");
      var users = whole(cells[at.users], line, "users"), conv = whole(cells[at.conversions], line, "conversions"), key = date + "|" + v;
      if (conv > users) no("Line " + line + ": more conversions than users. Count each user once.");
      if (seen.has(key)) no("Line " + line + ": a second row for this day and variant. Add them up first.");
      seen.add(key); days.add(date);
      if (variants.indexOf(v) < 0) variants.push(v);
      out.push({ date: date, variant: v, users: users, conversions: conv });
    });
    if (variants.length < 2) no("The file needs at least two variants.");
    if (variants.length > MAX_VARIANTS) no("The file has " + variants.length + " variants; " + MAX_VARIANTS + " is the most.");
    if (days.size > MAX_DAYS) no("The file has " + days.size + " days; " + MAX_DAYS + " is the most.");
    return { rows: out, variants: variants, days: Array.from(days).sort() };
  }

  // ---------------------------------------------------------------- the statistics, as in lift/stats.py
  function twoSided(z) {
    var x = Math.abs(z) / Math.SQRT2, t = 0, k;
    if (x < 2) return 2 * (1 - P.phi(Math.abs(z)));
    for (k = 80; k >= 1; k--) t = (k / 2) / (x + t);
    return Math.exp(-x * x) / Math.sqrt(Math.PI) / (x + t); // keeps its precision where 1 - phi rounds to 0
  }
  function lgamma(x) { // for halves and whole numbers, all chi-square needs here
    var g = x % 1 ? Math.log(Math.sqrt(Math.PI)) : 0; for (var i = x % 1 || 1; i < x; i++) g += Math.log(i); return g;
  }
  function chi2(x, k) {
    if (x <= 0) return 1;
    var s = k / 2, a = x / 2, i, front = Math.exp(-a + s * Math.log(a) - lgamma(s));
    if (a > s + 1) {
      var tiny = 1e-300, b = a + 1 - s, c = 1 / tiny, d = 1 / b, h = d;
      for (i = 1; i < 500; i++) {
        var an = -i * (i - s); b += 2;
        d = an * d + b; d = 1 / (Math.abs(d) > tiny ? d : tiny);
        c = b + an / c; c = Math.abs(c) > tiny ? c : tiny;
        h *= d * c; if (Math.abs(d * c - 1) < 1e-15) break;
      }
      return front * h;
    }
    var term = 1 / s, total = term;
    for (i = 1; Math.abs(term) > 1e-15 * Math.abs(total) && i < 500; i++) { term *= a / (s + i); total += term; }
    return Math.max(0, 1 - front * total);
  }
  function effect(mc, mt, vc, vt) {
    var se = Math.sqrt(vc + vt), diff = mt - mc, zc = P.zFor(1 - ALPHA / 2), z = se ? diff / se : 0, rel = mc ? diff / mc : 0;
    var sr = mc ? Math.sqrt(vt / Math.pow(mc, 2) + mt * mt * vc / Math.pow(mc, 4)) : 0;
    return { control: mc, treatment: mt, diff: diff, ci: [diff - zc * se, diff + zc * se], rel: rel, rel_ci: [rel - zc * sr, rel + zc * sr], z: z, p: twoSided(z), se: se, beat: P.phi(z) };
  }
  function proportion(cc, cn, tc, tn) {
    var pc = cn ? cc / cn : 0, pt = tn ? tc / tn : 0;
    if (!cn || !tn) return { control: pc, treatment: pt, diff: 0, ci: [-1, 1], rel: 0, rel_ci: [-1, 1], z: 0, p: 1, se: 0, beat: 0.5 };
    return effect(pc, pt, pc * (1 - pc) / cn, pt * (1 - pt) / tn);
  }
  function stratified(days) { // [[control users, conversions, variant users, conversions]]
    days = days.filter(function (d) { return d[0] > 1 && d[2] > 1; });
    var w = days.map(function (d) { return d[0] * d[2] / (d[0] + d[2]); }), total = sum(w); if (!total) return proportion(0, 0, 0, 0);
    function mean(i) { return sum(days.map(function (d, k) { return w[k] * d[i + 1] / d[i]; })) / total; }
    function spread(i) { return sum(days.map(function (d, k) { var p = d[i + 1] / d[i]; return w[k] * w[k] * p * (1 - p) / d[i]; })) / (total * total); }
    return effect(mean(0), mean(2), spread(0), spread(2));
  }
  function holm(ps) {
    var order = ps.map(function (_, i) { return i; }).sort(function (a, b) { return ps[a] - ps[b]; }), adj = [], keep = ps.map(function () { return false; }), top = 0, on = true;
    order.forEach(function (i, rank) { top = Math.max(top, Math.min(1, (ps.length - rank) * ps[i])); adj[i] = top; on = on && ps[i] <= ALPHA / (ps.length - rank); keep[i] = on; });
    return { adjusted: adj, significant: keep };
  }

  // ---------------------------------------------------------------- the verdict, by the rules in lift/analysis.py
  function decide(srmOk, full, enough, comps, nov) {
    if (!srmOk) return ["invalid", "The traffic split is broken, so any difference may come from who saw each variant, not from the change."];
    if (!full) return ["keep_running", enough ? "Enough users, but less than a week. Weekdays and weekends bring different people." : "Not enough users yet. An early difference on a small sample is usually noise."];
    var sig = comps.filter(function (c) { return c.significant; }), wins = sig.filter(function (c) { return c.res.diff > 0; });
    if (sig.some(function (c) { return c.res.diff < 0; }) && !wins.length) return ["dont_ship", "The variant lowers conversion."];
    if (nov && nov.faded) return ["dont_ship", "The lift came from novelty in the first week and didn't last."];
    if (!wins.length) return ["no_win", "No variant beats control once the comparisons are adjusted for how many were made."];
    return ["ship", wins[0].variant + " lifts conversion, and every check passes."];
  }
  function read(text, control, mde, split) {
    var f = parse(text), names = f.variants, days = f.days;
    if (control == null) control = names.find(function (v) { return CONTROL.test(v); }) || names[0];
    if (names.indexOf(control) < 0) no("No variant has the name chosen as control.");
    if (typeof mde !== "number" || !(mde >= 0.005 && mde <= 1)) no("The smallest lift must be from 0.5% to 100%.");
    var v = [control].concat(names.filter(function (x) { return x !== control; })), k = v.length;
    split = split || v.map(function () { return 1; });
    if (split.length !== k || !split.every(function (x) { return typeof x === "number" && x > 0 && x <= 1e6; })) no("The planned split needs " + k + " numbers, such as " + (k === 2 ? "50/50" : v.map(function () { return "1"; }).join("/")) + ".");
    var byDay = new Map(days.map(function (d) { return [d, v.map(function () { return [0, 0]; })]; }));
    f.rows.forEach(function (r) { byDay.get(r.date)[v.indexOf(r.variant)] = [r.users, r.conversions]; });
    var grid = days.map(function (d) { return byDay.get(d); });
    function tot(rows, i) { return [sum(rows.map(function (r) { return r[i][0]; })), sum(rows.map(function (r) { return r[i][1]; }))]; }
    function plain(rows, i) { var c = tot(rows, 0), t = tot(rows, i); return proportion(c[1], c[0], t[1], t[0]); }
    function daily(rows) { return stratified(rows.map(function (r) { return [r[0][0], r[0][1], r[1][0], r[1][1]]; })); }
    var all = v.map(function (_, i) { return tot(grid, i); }), counts = all.map(function (x) { return x[0]; });
    v.forEach(function (x, i) { if (!counts[i]) no("No users in " + x + "."); });
    var base = all[0][1] / all[0][0];
    if (!base) no("No conversions in " + control + ", so there is no rate to compare with.");
    if (base * (1 + mde) >= 1) no("That lift would take conversion past 100%. Choose a smaller one.");

    var n = sum(counts), expected = split.map(function (w) { return n * w / sum(split); }), srm = chi2(sum(counts.map(function (o, i) { return Math.pow(o - expected[i], 2) / expected[i]; })), k - 1);
    var need = P.sampleSize(base, mde, ALPHA, POWER), have = Math.min.apply(null, counts), full = have >= need && days.length >= 7, mix = null, moved = false;
    var pooled = v.slice(1).map(function (_, i) { return plain(grid, i + 1); });
    if (k === 2) {
      var same = daily(grid);
      moved = Math.abs(pooled[0].diff - same.diff) > Math.max(pooled[0].se, same.se);
      mix = { pooled: pooled[0], same: same, moved: moved };
    }
    var pair = function (rows) { return moved ? daily(rows) : plain(rows, 1); };
    var comps = pooled.map(function (r, i) { return { variant: v[i + 1], metric: "Conversion rate", res: moved ? mix.same : r, cuped: null }; }), h = holm(comps.map(function (c) { return c.res.p; }));
    comps.forEach(function (c, i) { c.p_adj = h.adjusted[i]; c.significant = h.significant[i]; });
    var seq = 1, series = !mix ? [] : days.map(function (d, i) {
      var rows = grid.slice(0, i + 1), r = pair(rows), q = r.se * r.se;
      if (q > 0) seq = Math.min(seq, Math.exp(Math.min(0, -0.5 * Math.log(q / (q + TAU2)) - TAU2 * r.diff * r.diff / (2 * q * (q + TAU2)))));
      return { day: i + 1, date: d, rel: r.rel, lo: r.rel_ci[0], hi: r.rel_ci[1], p: r.p, z: r.z, have: Math.min(tot(rows, 0)[0], tot(rows, 1)[0]), seq_p: seq };
    });
    var nov = null;
    if (mix && days.length > WEEK + 7) {
      var early = pair(grid.slice(0, WEEK)), late = pair(grid.slice(WEEK));
      nov = { early: early.rel, late: late.rel, late_ci: late.rel_ci, faded: early.p < ALPHA && early.rel > 0 && late.rel_ci[0] <= 0 };
    }
    var said = decide(srm >= SRM_P, full, have >= need, comps, nov);
    var checks = [{ id: "srm", ok: srm >= SRM_P, detail: { p: srm, counts: counts, expected: expected } }, { id: "power", ok: full, detail: { power: P.powerAt(base, mde, have, ALPHA) } }, { id: "multiple", ok: true, detail: {} }];
    if (mix) {
      checks.push({ id: "peeking", ok: full, detail: { seq_p: seq } });
      if (nov) checks.push({ id: "novelty", ok: !nov.faded, detail: {} });
      checks.push({ id: "mix", ok: !moved, detail: {} });
    }
    return { variants: v, verdict: said[0], why: said[1], checks: checks, comparisons: comps, best: comps.reduce(function (a, b) { return b.res.rel > a.res.rel ? b : a; }), series: series, novelty: nov, mix: mix,
      days: days.length, need: need, have: have, more_days: full ? 0 : Math.max(7 - days.length, Math.ceil(need * days.length / have) - days.length, 1), looks: null, segments: null, guardrails: [],
      daily: days.map(function (d, i) { return { date: d, users: grid[i].map(function (x) { return x[0]; }) }; }) };
  }
  return { read: read, parse: parse };
})();
if (typeof module !== "undefined") module.exports = LiftReader;
