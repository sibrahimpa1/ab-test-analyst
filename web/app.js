/* Lift demo. Statistics, checks, verdicts and memo checks were computed by the Python package
   and saved into the page; this file lays them out and runs the sign-off. The planner's
   maths is in planner.js, kept identical to lift/stats.py by a parity test. */
(function () {
  "use strict";
  var D = window.LIFT, P = window.LiftPlanner;
  var S = { user: "ana", view: "registry", id: null, stop: {}, plan: { base: 3.2, mde: 8, traffic: 6400, arms: 2, alpha: 0.05, power: 0.8 } };
  var ST = {}; D.items.forEach(function (it) { ST[it.e.id] = { state: "draft", decision: null }; });
  var posts = [];
  var $ = function (s) { return document.querySelector(s); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var pct = function (x, d) { return (x * 100 >= 0 ? "+" : "") + (x * 100).toFixed(d == null ? 1 : d) + "%"; };
  var fmt = function (n) { return Math.round(n).toLocaleString("en-US"); };
  var pv = function (p) { return p < 0.001 ? "< 0.001" : p.toFixed(3); };
  function item(id) { return D.items.filter(function (x) { return x.e.id === id; })[0]; }
  function toast(t) { var el = $("#toast"); el.textContent = t; el.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(function () { el.classList.remove("show"); }, 2800); }
  function stamp(v) { return '<span class="stamp v-' + v + '">' + esc(v === "invalid" ? "Invalid" : D.verdicts[v]) + "</span>"; }
  function name(u) { return D.people[u].name; }

  function chrome() {
    var d = new Date(D.today + "T12:00:00");
    $("#date").textContent = d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) + " · " + D.company + " growth team";
    $("#who").innerHTML = ["ana", "jonah"].map(function (u) { return '<button data-user="' + u + '" class="' + (S.user === u ? "on" : "") + '" title="' + esc(D.people[u].title) + '">' + esc(name(u)) + "</button>"; }).join("");
    document.querySelectorAll("#nav a").forEach(function (a) { a.classList.toggle("on", a.dataset.v === S.view || (S.view === "exp" && a.dataset.v === "registry")); });
  }

  /* ------------------------------------------------------------ registry */
  function storyFig(it) {
    var b = it.a.best.res;
    return '<div class="fig"><span><b>' + pct(b.rel) + "</b> conversion</span><span>p " + pv(b.p) + "</span><span>" + it.a.days + " days</span></div>";
  }
  function renderRegistry() {
    var lead = item("E-103"), rest = D.items.filter(function (x) { return x !== lead; });
    var tally = { ship: 0, dont_ship: 0, keep_running: 0, invalid: 0, no_win: 0, running: 0 };
    D.items.forEach(function (it) { tally[it.a.verdict]++; });
    var held = D.items.filter(function (it) { return it.memo.held_back; }).length;
    var h = '<div class="lead"><div><div class="kick">Caught before it shipped</div><h1><a href="#exp/E-103">The pricing page “won” after five days. It hadn’t.</a></h1>' +
      '<p class="deck">The dashboard showed +14.0% and p = 0.028 when the test was stopped. A test that allows for peeking puts that at p = ' + lead.a.series[lead.a.series.length - 1].seq_p.toFixed(2) + ", with 16,000 users of the 77,062 it needed.</p>" +
      '<div class="byline">' + stamp(lead.a.verdict) + "<span>" + esc(lead.e.area) + " · " + lead.a.days + " of " + lead.e.planned_days + ' planned days</span></div></div>' +
      '<div><div class="tally"><div><b>' + tally.ship + '</b><span>ship</span></div><div><b>' + (tally.dont_ship + tally.no_win) + '</b><span>don’t ship / no winner</span></div><div><b>' + (tally.keep_running + tally.invalid) + '</b><span>rerun or fix</span></div></div>' +
      '<p style="font:15px/1.55 var(--serif);color:var(--ink2);margin:14px 0 0">Every experiment below was analysed by code: traffic split, sample size, peeking, novelty, multiple comparisons and the refund-rate guardrail, then a verdict by fixed rules. Claude wrote each memo; ' + held + " of them were held back because they said something the numbers don’t.</p></div></div>";
    h += '<div class="cols">' + rest.map(function (it) {
      var bad = it.a.checks.filter(function (c) { return !c.ok; }).map(function (c) { return c.name; });
      return '<a class="story" href="#exp/' + it.e.id + '"><div class="meta"><span>' + esc(it.e.area) + " · " + it.e.id + "</span>" + stamp(it.a.verdict) + "</div><h2>" + esc(it.e.name) + "</h2>" + storyFig(it) + "<p>" + esc(it.a.why) + "</p>" +
        (bad.length ? '<div class="warnline">Failed: ' + esc(bad.join(", ")) + "</div>" : "") + (it.memo.held_back ? '<div class="warnline">Claude’s memo held back</div>' : "") + "</a>";
    }).join("") + "</div>";
    $("#view").innerHTML = h;
  }

  /* ------------------------------------------------------------ charts */
  function lineChart(it) {
    var s = it.a.series; if (!s.length) return "";
    var W = 700, H = 230, L = 46, B = 26, T = 10, n = s.length;
    var lo = Math.min.apply(null, s.map(function (x) { return x.lo; }).concat([-0.05])), hi = Math.max.apply(null, s.map(function (x) { return x.hi; }).concat([0.05]));
    lo = Math.max(lo, -0.6); hi = Math.min(hi, 0.8);
    var X = function (k) { return L + (W - L - 10) * (n === 1 ? 0.5 : (k - 1) / (n - 1)); }, Y = function (v) { return T + (H - T - B) * (1 - (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)); };
    var stop = S.stop[it.e.id] || n;
    var band = s.map(function (x) { return X(x.day) + "," + Y(x.hi); }).join(" ") + " " + s.slice().reverse().map(function (x) { return X(x.day) + "," + Y(x.lo); }).join(" ");
    var g = '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" role="img" aria-label="Cumulative lift with its 95% interval">';
    [lo, 0, hi].forEach(function (v) { g += '<line x1="' + L + '" x2="' + (W - 10) + '" y1="' + Y(v) + '" y2="' + Y(v) + '" stroke="' + (v === 0 ? "#1b1714" : "#e2cfbd") + '"' + (v === 0 ? "" : ' stroke-dasharray="3 3"') + '/><text x="' + (L - 6) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + pct(v, 0) + "</text>"; });
    g += '<polygon points="' + band + '" fill="rgba(27,23,20,.09)"/>';
    g += '<polyline points="' + s.map(function (x) { return X(x.day) + "," + Y(x.rel); }).join(" ") + '" fill="none" stroke="#1b1714" stroke-width="2"/>';
    s.forEach(function (x) { if (x.p < D.settings.alpha) g += '<circle cx="' + X(x.day) + '" cy="' + Y(x.rel) + '" r="2.6" fill="#b3261e"><title>Day ' + x.day + ": naive p " + pv(x.p) + "</title></circle>"; });
    g += '<line x1="' + X(stop) + '" x2="' + X(stop) + '" y1="' + T + '" y2="' + (H - B) + '" stroke="#a05f00" stroke-width="1.5"/>';
    for (var k = 1; k <= n; k += Math.max(1, Math.round(n / 7))) g += '<text x="' + X(k) + '" y="' + (H - 6) + '" text-anchor="' + (k === 1 ? "start" : k === n ? "end" : "middle") + '">day ' + k + "</text>";
    g += "</svg>";
    var at = s[stop - 1];
    return '<div class="figure"><h3>Lift as it looked each day</h3>' + g + '<div class="slider"><span>If you had stopped on</span><input type="range" min="1" max="' + n + '" value="' + stop + '" data-stop="' + it.e.id + '"><b class="num">day ' + stop + "</b></div>" +
      '<div class="peek"><span>Lift <b>' + pct(at.rel) + '</b></span><span>Dashboard p <b class="' + (at.p < 0.05 ? "neg" : "") + '">' + pv(at.p) + '</b></span><span>Peeking-safe p <b>' + at.seq_p.toFixed(3) + "</b></span><span>" + (at.p < 0.05 && at.seq_p >= 0.05 ? "<b class=neg>A dashboard would call this a win. It isn’t one yet.</b>" : at.seq_p < 0.05 ? "<b class=sig>Holds up even allowing for peeking.</b>" : "Not significant either way.") + "</span></div>" +
      '<div class="cap"><b>Shaded: the 95% interval.</b> Red dots are days when the naive p-value dipped under 0.05. The peeking-safe p-value (a mixture sequential test) stays valid however often you look.</div></div>';
  }
  function splitChart(it) {
    var v = it.e.variants; if (v.length !== 2) return "";
    var d = it.daily, W = 700, H = 130, L = 46, B = 22, T = 8, n = d.length;
    var shares = d.map(function (x) { return x.v[v[1]].users / (x.v[v[0]].users + x.v[v[1]].users); });
    var lo = Math.min(0.46, Math.min.apply(null, shares) - 0.02), hi = 0.54, X = function (k) { return L + (W - L - 10) * k / Math.max(1, n - 1); }, Y = function (s) { return T + (H - T - B) * (1 - (s - lo) / (hi - lo)); };
    var g = '<svg viewBox="0 0 ' + W + " " + H + '" width="100%">';
    (lo < 0.4 ? [0.1, 0.3, 0.5] : [0.47, 0.5, 0.53]).forEach(function (s) { g += '<line x1="' + L + '" x2="' + (W - 10) + '" y1="' + Y(s) + '" y2="' + Y(s) + '" stroke="' + (s === 0.5 ? "#1b1714" : "#e2cfbd") + '"/><text x="' + (L - 6) + '" y="' + (Y(s) + 4) + '" text-anchor="end">' + (s * 100).toFixed(0) + "%</text>"; });
    g += '<polyline points="' + shares.map(function (s, k) { return X(k) + "," + Y(s); }).join(" ") + '" fill="none" stroke="' + (it.a.checks[0].ok ? "#0b7a4b" : "#6b3fa0") + '" stroke-width="2"/></svg>';
    return '<div class="figure"><h3>Share of users in ' + esc(v[1]) + ", by day</h3>" + g + '<div class="cap">' + esc(it.a.checks[0].text) + "</div></div>";
  }
  function forest(it) {
    var c = it.a.comparisons, W = 700, rowH = 30, L = 230, H = c.length * rowH + 30;
    var lo = Math.min.apply(null, c.map(function (x) { return x.res.rel_ci[0]; }).concat([-0.05])), hi = Math.max.apply(null, c.map(function (x) { return x.res.rel_ci[1]; }).concat([0.05]));
    var X = function (v) { return L + (W - L - 20) * (v - lo) / (hi - lo); };
    var g = '<svg viewBox="0 0 ' + W + " " + H + '" width="100%"><line x1="' + X(0) + '" x2="' + X(0) + '" y1="4" y2="' + (H - 22) + '" stroke="#1b1714"/>';
    c.forEach(function (x, i) {
      var y = 18 + i * rowH, col = x.significant ? (x.res.rel > 0 ? "#0b7a4b" : "#b3261e") : x.res.p < 0.05 ? "#a05f00" : "#776b62";
      g += '<text x="0" y="' + (y + 4) + '" style="fill:#1b1714;font-weight:600">' + esc(x.variant) + '</text><text x="' + (L - 10) + '" y="' + (y + 4) + '" text-anchor="end">' + esc(x.metric) + "</text>";
      g += '<line x1="' + X(x.res.rel_ci[0]) + '" x2="' + X(x.res.rel_ci[1]) + '" y1="' + y + '" y2="' + y + '" stroke="' + col + '" stroke-width="3"/><circle cx="' + X(x.res.rel) + '" cy="' + y + '" r="5" fill="' + col + '"><title>' + esc(x.variant + " · " + x.metric + ": " + pct(x.res.rel) + ", p " + pv(x.res.p) + ", adjusted " + pv(x.p_adj)) + "</title></circle>";
    });
    [lo, 0, hi].forEach(function (v) { g += '<text x="' + X(v) + '" y="' + (H - 6) + '" text-anchor="middle">' + pct(v, 0) + "</text>"; });
    g += "</svg>";
    return '<div class="figure"><h3>Every comparison, with its interval</h3>' + g + '<div class="cap"><b>Green or red:</b> significant after Holm adjustment. <b>Amber:</b> under 0.05 on its own, but not once you account for how many comparisons were made.</div></div>';
  }
  function guardChart(it) {
    var g = it.a.guardrails, tol = D.settings.guardrail_tolerance, W = 700, rowH = 28, L = 160, H = g.length * rowH + 30;
    var lo = Math.min(-0.3, Math.min.apply(null, g.map(function (x) { return x.rel_ci[0]; }))), hi = Math.max(0.3, Math.max.apply(null, g.map(function (x) { return x.rel_ci[1]; })));
    var X = function (v) { return L + (W - L - 20) * (v - lo) / (hi - lo); };
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" width="100%"><rect x="' + X(tol) + '" y="4" width="' + (X(hi) - X(tol)) + '" height="' + (H - 26) + '" fill="rgba(179,38,30,.08)"/><line x1="' + X(0) + '" x2="' + X(0) + '" y1="4" y2="' + (H - 22) + '" stroke="#1b1714"/>';
    g.forEach(function (x, i) { var y = 18 + i * rowH, col = x.harmed ? "#b3261e" : "#776b62"; s += '<text x="0" y="' + (y + 4) + '" style="fill:#1b1714;font-weight:600">' + esc(x.variant) + '</text><line x1="' + X(x.rel_ci[0]) + '" x2="' + X(x.rel_ci[1]) + '" y1="' + y + '" y2="' + y + '" stroke="' + col + '" stroke-width="3"/><circle cx="' + X(x.rel) + '" cy="' + y + '" r="5" fill="' + col + '"/>'; });
    s += '<text x="' + X(tol) + '" y="' + (H - 6) + '" text-anchor="middle" style="fill:#b3261e">+' + (tol * 100).toFixed(0) + '% tolerance</text><text x="' + X(0) + '" y="' + (H - 6) + '" text-anchor="middle">0</text></svg>';
    return '<div class="figure"><h3>Guardrail: change in refund rate</h3>' + s + '<div class="cap">The change fails the guardrail when the refund rate is significantly higher and past the tolerance (shaded).</div></div>';
  }
  function noveltyChart(it) {
    var n = it.a.novelty; if (!n) return "";
    var W = 700, H = 110, L = 150, mx = Math.max(0.2, n.early, n.late_ci[1]), mn = Math.min(-0.05, n.late_ci[0]);
    var X = function (v) { return L + (W - L - 30) * (v - mn) / (mx - mn); };
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" width="100%"><line x1="' + X(0) + '" x2="' + X(0) + '" y1="6" y2="' + (H - 20) + '" stroke="#1b1714"/>' +
      '<text x="0" y="30" style="fill:#1b1714;font-weight:600">First week</text><rect x="' + Math.min(X(0), X(n.early)) + '" y="18" width="' + Math.abs(X(n.early) - X(0)) + '" height="18" fill="#a05f00"/><text x="' + (X(n.early) + 6) + '" y="31">' + pct(n.early) + "</text>" +
      '<text x="0" y="70" style="fill:#1b1714;font-weight:600">After it</text><rect x="' + Math.min(X(0), X(n.late)) + '" y="58" width="' + Math.abs(X(n.late) - X(0)) + '" height="18" fill="' + (n.faded ? "#b3261e" : "#0b7a4b") + '"/><line x1="' + X(n.late_ci[0]) + '" x2="' + X(n.late_ci[1]) + '" y1="67" y2="67" stroke="#1b1714" stroke-width="1.5"/><text x="' + (X(Math.max(n.late, n.late_ci[1])) + 6) + '" y="71">' + pct(n.late) + "</text></svg>";
    return '<div class="figure"><h3>Novelty: first week against the rest</h3>' + s + '<div class="cap">' + (n.faded ? "<b>The lift faded.</b> After the first week its interval includes zero." : "The effect holds after the first week.") + "</div></div>";
  }

  /* ------------------------------------------------------------ one experiment */
  function renderExp() {
    var it = item(S.id); if (!it) { location.hash = "#registry"; return; }
    var a = it.a, e = it.e, b = a.best, m = it.memo, st = ST[e.id];
    var h = '<a href="#registry" style="font-size:13px;color:var(--mute);text-decoration:none">← All experiments</a><div class="art"><article>';
    h += '<div class="byline" style="margin-top:6px">' + stamp(st.decision ? st.decision.decision : a.verdict) + "<span>" + esc(e.area) + " · " + e.id + " · " + e.start + " · " + a.days + " of " + e.planned_days + " planned days · " + e.variants.length + " variants</span></div>";
    h += "<h1 style=\"margin-top:10px\">" + esc(e.name) + '</h1><p class="deck">' + esc(a.why) + '</p><p class="hyp">' + esc(e.hypothesis) + "</p>";
    h += '<div class="big"><div><span>' + esc(b.variant) + ", conversion</span><b>" + pct(b.res.rel) + '</b></div><div><span>95% interval</span><b style="font-size:22px">' + pct(b.res.rel_ci[0]) + " to " + pct(b.res.rel_ci[1]) + '</b></div><div><span>p · after Holm</span><b style="font-size:22px">' + pv(b.res.p) + " · " + pv(b.p_adj) + '</b></div><div><span>Users per variant</span><b style="font-size:22px">' + fmt(a.have) + "</b></div></div>";
    h += lineChart(it) + splitChart(it) + forest(it) + noveltyChart(it) + guardChart(it);
    var use = m.use, draft = m.draft;
    h += '<div class="memo"><div class="from"><span>Decision memo · ' + (m.held_back ? "written by code" : "drafted by Claude, checked") + "</span><span>" + stamp(use.verdict) + "</span></div><h2>" + esc(use.headline) + "</h2><p>" + esc(use.body) + "</p>" +
      (st.decision && st.decision.override ? '<p style="font-size:14px;color:var(--dont)"><i>Decision differs from the analysis. ' + esc(name(st.decision.by)) + ": " + esc(st.decision.reason) + "</i></p>" : "") + "</div>";
    if (m.held_back) h += '<div class="held"><b>Claude’s draft was held back.</b><ul>' + m.problems.map(function (p) { return "<li>" + esc(p) + "</li>"; }).join("") + '</ul><p style="margin:8px 0 0"><s>' + esc(draft.headline) + " — " + esc(draft.body) + "</s></p></div>";
    h += '<div class="figure"><h3>The numbers</h3><table class="t"><thead><tr><th>Variant</th><th>Metric</th><th>Control</th><th>Variant</th><th>Change</th><th>p</th><th>Adjusted</th></tr></thead><tbody>' + a.comparisons.map(function (c) {
      var money = c.metric !== "Conversion rate", f = function (x) { return money ? "€" + x.toFixed(2) : (x * 100).toFixed(2) + "%"; };
      return "<tr><td>" + esc(c.variant) + "</td><td>" + esc(c.metric) + '</td><td class="r">' + f(c.res.control) + '</td><td class="r">' + f(c.res.treatment) + '</td><td class="r ' + (c.significant ? (c.res.rel > 0 ? "sig" : "neg") : "") + '">' + pct(c.res.rel) + '</td><td class="r">' + pv(c.res.p) + '</td><td class="r">' + pv(c.p_adj) + "</td></tr>";
    }).join("") + "</tbody></table></div></article>";
    h += '<aside class="side"><h3>Checks</h3>' + a.checks.map(function (c) { return '<div class="check' + (c.ok ? "" : " bad") + '"><i>' + (c.ok ? "✓" : "!") + "</i><div><b>" + esc(c.name) + "</b><span>" + esc(c.text) + "</span></div></div>"; }).join("");
    h += decideHTML(it) + "</aside></div>";
    $("#view").innerHTML = h;
  }
  function decideHTML(it) {
    var st = ST[it.e.id], a = it.a, steps = [["draft", "Analysis"], ["submitted", "Submitted"], ["signed", "Signed off"], ["published", "Posted"]], idx = steps.map(function (s) { return s[0]; }).indexOf(st.state);
    var h = '<div class="decide"><h3 style="border:0;padding:0">Decision</h3><div class="steps">' + steps.map(function (s, i) { return '<span class="' + (i === idx ? "on" : i < idx ? "done" : "") + '">' + s[1] + "</span>"; }).join("") + "</div>";
    if (a.verdict === "running") return h + '<p style="font-size:13.5px">Still collecting users. Nothing to decide until it reaches ' + fmt(a.need) + " per variant.</p></div>";
    if (st.state === "draft") h += S.user === "ana" ? '<p style="font-size:13.5px">Send the analysis and the checked memo to ' + esc(name("jonah")) + '.</p><button class="btn" data-act="submit">Submit for sign-off</button>' : '<p style="font-size:13.5px">Waiting for ' + esc(name("ana")) + " to submit.</p>";
    else if (st.state === "submitted") {
      if (S.user === "jonah") h += '<p style="font-size:13.5px">The analysis says <b>' + esc(a.label) + '</b>. Sign it off, or decide otherwise with a reason that goes into the memo.</p><select id="dec">' + Object.keys(D.verdicts).filter(function (k) { return k !== "running"; }).map(function (k) { return '<option value="' + k + '"' + (k === a.verdict ? " selected" : "") + ">" + esc(D.verdicts[k]) + "</option>"; }).join("") + '</select><textarea id="why" rows="3" placeholder="Reason, if you go against the analysis"></textarea><div style="margin-top:8px"><button class="btn" data-act="sign">Sign off</button></div>';
      else h += '<p style="font-size:13.5px">Submitted. Waiting for ' + esc(name("jonah")) + "’s sign-off.</p>";
    } else if (st.state === "signed") h += '<p style="font-size:13.5px">Signed off by ' + esc(name(st.decision.by)) + ": <b>" + esc(D.verdicts[st.decision.decision]) + '</b>.</p><button class="btn" data-act="post">Post to #growth-experiments</button>';
    else h += '<p style="font-size:13.5px">Posted to #growth-experiments.</p>';
    var p = posts.filter(function (x) { return x.id === it.e.id; })[0];
    if (p) h += '<div class="slack"><div class="ch"># growth-experiments</div>' + esc(p.text) + "</div>";
    return h + "</div>";
  }

  /* ------------------------------------------------------------ planner */
  function renderPlanner() {
    var p = S.plan, a = p.alpha / Math.max(1, p.arms - 1), n = P.sampleSize(p.base / 100, p.mde / 100, a, p.power), per = p.traffic / p.arms, days = Math.ceil(n / per), weeks = Math.ceil(days / 7);
    var f = function (k, label, min, max, step, unit) { return '<div class="field"><label><span>' + label + '</span><span class="num">' + p[k] + (unit || "") + '</span></label><input type="range" data-plan="' + k + '" min="' + min + '" max="' + max + '" step="' + step + '" value="' + p[k] + '"></div>'; };
    var h = '<h1>Plan a test before you run it</h1><p class="deck">How many users you need depends on your baseline and the smallest lift worth finding. Decide it now, so nobody stops the test on a good-looking day.</p><div class="plan"><div>' +
      f("base", "Baseline conversion", 0.5, 20, 0.1, "%") + f("mde", "Smallest lift worth finding", 1, 40, 1, "%") + f("traffic", "Visitors per day", 500, 50000, 500) + f("arms", "Variants, including control", 2, 5, 1) +
      '<div class="field"><label><span>Significance</span></label><select data-plan="alpha" style="width:100%;padding:6px;border:1px solid var(--rule);background:#fff">' + [0.01, 0.05, 0.1].map(function (a) { return "<option" + (a === p.alpha ? " selected" : "") + ">" + a + "</option>"; }).join("") + "</select></div>" +
      '<div class="field"><label><span>Power</span></label><select data-plan="power" style="width:100%;padding:6px;border:1px solid var(--rule);background:#fff">' + [0.8, 0.9].map(function (a) { return "<option" + (a === p.power ? " selected" : "") + ">" + a + "</option>"; }).join("") + "</select></div></div>";
    h += '<div><div class="figure"><h3>You need</h3><div class="answer">' + fmt(n) + '</div><p style="margin:4px 0 0">users per variant, so about <b>' + days + " days</b> at your traffic. Run whole weeks: <b>" + weeks + " week" + (weeks !== 1 ? "s" : "") + "</b>.</p>" +
      '<p style="font:15px/1.6 var(--serif);color:var(--ink2)">' + (p.arms > 2 ? "With " + (p.arms - 1) + " variants against control, each comparison is planned at significance " + a.toFixed(3) + " so a lucky one can’t pass as a win; each extra variant costs traffic and sensitivity. " : "One variant against control, so no adjustment is needed. ") + (weeks > 6 ? "<b>Over six weeks is long:</b> raise the smallest lift worth finding, or test on a page with more traffic." : "") + "</p></div>";
    var pts = [], W = 700, H = 200, L = 40, B = 24;
    for (var k = 0; k <= 30; k++) { var nn = n * k / 15; pts.push([nn, nn ? P.powerAt(p.base / 100, p.mde / 100, nn, a) : 0]); }
    var X = function (v) { return L + (W - L - 10) * v / (2 * n); }, Y = function (v) { return 8 + (H - 8 - B) * (1 - v); };
    var g = '<svg viewBox="0 0 ' + W + " " + H + '" width="100%">' + [0, 0.5, 0.8, 1].map(function (v) { return '<line x1="' + L + '" x2="' + (W - 10) + '" y1="' + Y(v) + '" y2="' + Y(v) + '" stroke="#e2cfbd"/><text x="' + (L - 6) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + v * 100 + "%</text>"; }).join("") +
      '<polyline points="' + pts.map(function (q) { return X(q[0]) + "," + Y(q[1]); }).join(" ") + '" fill="none" stroke="#1b1714" stroke-width="2"/><line x1="' + X(n) + '" x2="' + X(n) + '" y1="8" y2="' + (H - B) + '" stroke="#a05f00"/><text x="' + X(n) + '" y="' + (H - 6) + '" text-anchor="middle">' + fmt(n) + "</text></svg>";
    h += '<div class="figure"><h3>Chance of catching a real ' + p.mde + "% lift, by users per variant</h3>" + g + '<div class="cap">Stopping at half the sample leaves you a coin flip: a real effect is as likely to be missed as found.</div></div></div></div>';
    $("#view").innerHTML = h;
  }

  /* ------------------------------------------------------------ rules + evals */
  function renderRules() {
    var r = [["Traffic split", "If users didn’t split as planned (χ² p under " + D.settings.srm_p + "), the test is invalid. Bots, redirects and caching all cause this, and they bias the result."],
      ["Stopped early", "If the test stopped before its planned sample, keep running. Daily p-values cross 0.05 by chance; a peeking-safe test is shown alongside so you can see the difference."],
      ["Guardrails", "If the refund rate is significantly higher and past " + (D.settings.guardrail_tolerance * 100) + "%, don’t ship, however good conversion looks."],
      ["Losses", "If a variant significantly lowers conversion, don’t ship it."],
      ["Novelty", "If the lift was there in the first week but its interval includes zero afterwards, don’t ship: it was the change, not the improvement."],
      ["Many comparisons", "Every variant and metric is compared, and p-values are Holm-adjusted. If nothing survives, there is no winner."],
      ["Ship", "Only when all of the above pass and conversion is significantly higher."]];
    var h = '<h1>How a verdict is decided</h1><p class="deck">The rules run in this order, and the first one that applies decides. Claude writes the memo; it never picks the verdict, and a memo that disagrees with the rules is held back.</p><div style="max-width:780px;margin-top:16px">' +
      r.map(function (x, i) { return '<div class="rule"><span class="n">' + (i + 1) + '</span><div><b style="font:700 18px var(--serif)">' + x[0] + '</b><p style="margin:4px 0 0;font:15px/1.55 var(--serif);color:var(--ink2)">' + esc(x[1]) + "</p></div></div>"; }).join("") +
      '<div class="rule"><span class="n">✎</span><div><b style="font:700 18px var(--serif)">The memo</b><p style="margin:4px 0 0;font:15px/1.55 var(--serif);color:var(--ink2)">Every number in Claude’s memo must come from the analysis. It must name what decided the verdict (the split, the refund rate, the first week). Words like “proves” or “guaranteed” are not allowed. A memo that fails any of this is replaced by a plain one written by code.</p></div></div></div>';
    $("#view").innerHTML = h;
  }
  function renderEvals() {
    var E = D.evals, G = { running_tests_cant_be_decided: "A running test can’t be submitted", sign_off_needs_submission: "Sign-off needs a submission", only_approver_signs: "Only the Head of Growth signs off", override_needs_a_reason: "Going against the analysis needs a real reason", invalid_test_cant_ship: "An invalid test can’t be shipped", no_post_before_sign_off: "Nothing is posted before sign-off", post_is_idempotent: "Posting twice posts once", override_is_visible_in_post: "An override is visible in the post", held_back_memo_never_posted: "A held-back memo is never posted" };
    var h = '<h1>Evals</h1><p class="deck">Each experiment was simulated with a known truth, and four memos carry planted mistakes. The run passes only if every verdict matches, every planted mistake is caught and nothing else is flagged. <span class="stamp ' + (E.ok ? "v-ship" : "v-dont_ship") + '">' + (E.ok ? "passing" : "failing") + '</span></p><div class="plan" style="grid-template-columns:1fr 1fr"><div class="figure"><h3>Verdicts against the planted truth</h3><table class="t"><tbody>' +
      E.verdicts.map(function (v) { return '<tr><td><a href="#exp/' + v.id + '">' + v.id + "</a> " + esc(v.name) + "</td><td>" + stamp(v.got) + '</td><td class="' + (v.ok ? "yes" : "no") + '">' + (v.ok ? "matches" : "wrong") + "</td></tr>"; }).join("") + '</tbody></table></div><div class="figure"><h3>Memos</h3><table class="t"><tbody>' +
      E.memos.map(function (m) { return "<tr><td>" + m.id + "</td><td>" + esc(m.planted || "clean") + '</td><td class="' + (m.ok ? "yes" : "no") + '">' + (m.held_back ? "held back" : "passed") + "</td></tr>"; }).join("") + '</tbody></table><h3 style="margin-top:16px">Workflow</h3><table class="t"><tbody>' +
      Object.keys(E.guards).map(function (k) { return "<tr><td>" + esc(G[k] || k) + '</td><td class="' + (E.guards[k] ? "yes" : "no") + '">' + (E.guards[k] ? "holds" : "fails") + "</td></tr>"; }).join("") + "</tbody></table></div></div>";
    $("#view").innerHTML = h;
  }

  /* ------------------------------------------------------------ the service: monitoring and admin */
  function dayChart(o) {
    // o: {w, h, n, series:[{vals, cls, label}], y:[lo,hi], log, thresh:{v,label}, marks:[{x,label}], fmtY}
    var W = o.w, H = o.h, L = 46, R = 12, T = 12, B = 26, n = o.n;
    var X = function (i) { return L + (W - L - R) * (n > 1 ? i / (n - 1) : 0); };
    var tr = function (v) { return o.log ? Math.log10(Math.max(v, 1e-12)) : v; };
    var lo = tr(o.y[0]), hi = tr(o.y[1]);
    var Y = function (v) { var t = Math.min(hi, Math.max(lo, tr(v))); return T + (H - T - B) * (1 - (t - lo) / (hi - lo)); };
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" class="lc" role="img" aria-label="' + esc(o.aria || "") + '">';
    (o.ticks || []).forEach(function (t) { s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(t) + '" y2="' + Y(t) + '" class="grid"/><text x="' + (L - 6) + '" y="' + (Y(t) + 4) + '" text-anchor="end" class="ax">' + esc(o.fmtY ? o.fmtY(t) : t) + "</text>"; });
    if (o.thresh) s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(o.thresh.v) + '" y2="' + Y(o.thresh.v) + '" class="th"/><text x="' + (o.thresh.right ? W - R - 4 : L + 6) + '" y="' + (Y(o.thresh.v) + 13) + '"' + (o.thresh.right ? ' text-anchor="end"' : "") + ' class="thl">' + esc(o.thresh.label) + "</text>";
    (o.marks || []).forEach(function (m, k) { var right = m.left || X(m.x) > W - 110; s += '<line x1="' + X(m.x) + '" x2="' + X(m.x) + '" y1="' + T + '" y2="' + (H - B) + '" class="mk"/><text x="' + (X(m.x) + (right ? -4 : 4)) + '" y="' + (o.marksBottom ? H - B - 8 - k * 14 : T + 10 + k * 14) + '"' + (right ? ' text-anchor="end"' : "") + ' class="mkl">' + esc(m.label) + "</text>"; });
    o.series.forEach(function (se) {
      var pts = se.vals.map(function (v, i) { return v == null ? null : X(i + (se.offset || 0)).toFixed(1) + "," + Y(v).toFixed(1); }).filter(Boolean);
      s += '<polyline points="' + pts.join(" ") + '" class="ln ' + se.cls + '"/>';
      se.vals.forEach(function (v, i) { if (v != null) s += '<circle cx="' + X(i + (se.offset || 0)).toFixed(1) + '" cy="' + Y(v).toFixed(1) + '" r="2.6" class="pt ' + se.cls + '"/>'; });
    });
    for (var i = 0; i < n; i += Math.max(1, Math.ceil(n / 8))) s += '<text x="' + X(i) + '" y="' + (H - 8) + '" text-anchor="middle" class="ax">' + (o.xl ? esc(o.xl(i)) : "day " + (i + 1)) + "</text>";
    return s + "</svg>";
  }
  function dshort(iso) { var p = iso.split("-"); return +p[2] + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][+p[1] - 1]; }

  function renderMonitor() {
    var V = D.svc, U = V.users, X = {}; V.experiments.forEach(function (x) { X[x.id] = x; });
    var dec = {}; V.decisions.forEach(function (d) { dec[d.id] = d; });
    var who = function (u) { return U[u] ? U[u].name : u; };
    var h = '<h1>The experiments desk</h1><p class="deck">Three weeks of the service watching the tests that were live. Every morning it pulls yesterday’s numbers, checks the traffic split and the refund rate while a test runs, and reads a test only when it has the users it was planned for.</p>';
    var srm = V.alerts.filter(function (a) { return a.kind === "srm"; })[0], gr = V.alerts.filter(function (a) { return a.kind === "guardrail"; })[0];
    h += '<div class="kp">' + [
      ["1 day", "from a broken split to the alert", srm ? "E-108, " + srm.raised_at.replace(" 06:00", "") : ""],
      ["day " + gr.day, "a harmful test stopped, of 21 planned", "E-109, refund rate " + pct(gr.rel, 0)],
      ["day 26", "when E-107 had its users, not day 21", "read then: no winner"],
      [V.decisions.filter(function (d) { return d.status === "posted"; }).length + " posted", "memos, each after sign-off", "once each, in " + V.settings.channel]
    ].map(function (k) { return '<div><b class="num">' + esc(k[0]) + "</b><span>" + esc(k[1]) + '</span><i>' + esc(k[2]) + "</i></div>"; }).join("") + "</div>";
    // E-108: split
    var e8 = X["E-108"], c8 = e8.checks;
    var restartAt = c8.findIndex(function (c, i) { return i > 0 && c.day < c8[i - 1].day; });
    h += '<div class="desk"><div class="figure"><div class="fh"><span class="kick">Cart · ' + e8.id + '</span><h2>' + esc(e8.name) + '</h2></div>' +
      dayChart({ w: 520, h: 210, n: c8.length, log: true, y: [1e-8, 1], ticks: [1, 1e-2, 1e-4, 1e-6, 1e-8], fmtY: function (t) { return t === 1 ? "1" : "1e" + Math.round(Math.log10(t)); },
        series: [{ vals: c8.map(function (c) { return c.srm_p; }), cls: "s1" }], thresh: { v: 0.001, label: "alert below p 0.001", right: true }, marksBottom: true,
        marks: [{ x: c8.findIndex(function (c) { return c.srm_p < 0.001; }), label: "alert, paused", left: true }, { x: restartAt, label: "restarted" }], xl: function (i) { return dshort(c8[i].date); }, aria: "Traffic split p-value by day" }) +
      '<p class="cap"><b>The split broke on 5 Dec.</b> ' + esc(srm.counts[0].toLocaleString("en-US")) + " users saw the control and " + esc(srm.counts[1].toLocaleString("en-US")) + " the variant, against an even plan. The sync on " + esc(srm.raised_at) + " raised the alert; " + who(e8.paused_by) + " paused it (Mei, the product manager, was refused). The cause: " + esc(srm.resolution.split(";")[0].toLowerCase()) + ". It restarted on " + esc(e8.restarted_at.replace(" 11:00", "")) + " with the " + e8.set_aside + " affected days set aside, and the split has held since.</p></div>";
    // E-109: guardrail
    var e9 = X["E-109"], c9 = e9.checks, d9 = dec["E-109"];
    h += '<div class="figure"><div class="fh"><span class="kick">Product page · ' + e9.id + '</span><h2>' + esc(e9.name) + '</h2></div>' +
      dayChart({ w: 520, h: 210, n: c9.length, log: true, y: [1e-3, 1], ticks: [1, 0.1, 0.01, 0.001], fmtY: function (t) { return String(t); },
        series: [{ vals: c9.map(function (c) { return c.g_p; }), cls: "s2" }, { vals: c9.map(function (c) { return c.g_seq_p; }), cls: "s1" }], thresh: { v: 0.05, label: "0.05" },
        marks: [{ x: gr.day - 1, label: "stopped" }], xl: function (i) { return dshort(c9[i].date); }, aria: "Refund rate p-values by day" }) +
      '<p class="leg"><span class="k s2"></span>daily p-value, as a dashboard shows it <span class="k s1"></span>always-valid p-value</p>' +
      '<p class="cap"><b>Refunds up ' + pct(gr.rel, 0) + ".</b> A daily p-value was under 0.05 from day 1; acting on it would mean stopping good tests on noise too. The always-valid test, which allows looking every day, crossed on day " + gr.day + ". " + who(e9.stopped_by) + " stopped it (Ana was refused: stopping is the Head of Growth’s call), the analysis said " + esc(D.verdicts[d9.verdict].toLowerCase()) + ", and the memo was posted after sign-off.</p></div>";
    // E-107: users against the plan
    var e7 = X["E-107"], c7 = e7.checks, d7 = dec["E-107"], need = c7[0].need;
    var all7 = c7.map(function (c) { return c.have; });
    h += '<div class="figure"><div class="fh"><span class="kick">Search · ' + e7.id + '</span><h2>' + esc(e7.name) + '</h2></div>' +
      dayChart({ w: 520, h: 210, n: c7.length, y: [0, 90000], ticks: [0, 30000, 60000, 90000], fmtY: function (t) { return t / 1000 + "k"; },
        series: [{ vals: all7, cls: "s1" }], thresh: { v: need, label: "needed: " + need.toLocaleString("en-US") + " per variant" },
        marks: [{ x: c7.findIndex(function (c) { return c.date === "2026-12-16"; }), label: "day 21, planned end" }], xl: function (i) { return dshort(c7[i].date); }, aria: "Users per variant against the sample needed" }) +
      '<p class="cap"><b>Planned for 21 days, needed 26.</b> On day 21 it had ' + e7.extended.have.toLocaleString("en-US") + " of the " + need.toLocaleString("en-US") + " users per variant it needed, so the service kept it running instead of reading it. On day 25 a dashboard showed p = 0.04. On day 26 it had its users; the analysis ran on its own and found " + esc(D.verdicts[d7.verdict].toLowerCase()) + ": " + pct(d7.rel) + " with an interval from " + pct(d7.ci[0]) + " to " + pct(d7.ci[1]) + ".</p></div>";
    // decisions
    h += '<div class="figure"><div class="fh"><span class="kick">Decisions</span><h2>Read, signed, posted</h2></div><table class="t"><thead><tr><th>Experiment</th><th>Verdict</th><th>Analysed</th><th>Submitted</th><th>Signed</th><th>Posted</th></tr></thead><tbody>' +
      V.decisions.map(function (d) { return "<tr><td><b>" + d.id + "</b> " + esc(d.name) + '<div class="small">' + (d.held_back ? "Claude’s draft said what the numbers don’t, so it was held back; the memo written by code was posted." : "Claude’s memo passed its checks.") + "</div></td><td>" + stamp(d.verdict) + '</td><td class="small">' + esc(d.analysed_at) + '</td><td class="small">' + esc(d.submitted_at) + "<br>" + who(d.submitted_by) + '</td><td class="small">' + esc(d.signed_at) + "<br>" + who(d.signed_by) + '</td><td class="small">' + esc(d.posted_at) + "</td></tr>"; }).join("") + "</tbody></table></div></div>";
    $("#view").innerHTML = h;
  }

  function renderAdmin() {
    var V = D.svc, R = V.roles, U = V.users, refusals = V.audit.filter(function (e) { return e.action === "refused"; }).length;
    var h = '<h1>Admin</h1><p class="deck">Every sync, analysis, memo and notice is a background job with an idempotency key. Failures retry with backoff; a job that can never succeed waits in the error queue for an admin. Every action, and every refusal, is in a hash-chained audit log.</p>';
    h += '<div class="kp">' + [[V.counts.done || 0, "jobs done"], [V.notable.length, "recovered after a failure"], [refusals, "refused by role"], [V.verify.ok ? "intact" : "broken", "audit chain"]].map(function (k) { return '<div><b class="num">' + esc(k[0]) + "</b><span>" + esc(k[1]) + "</span></div>"; }).join("") + "</div>";
    h += '<div class="desk"><div class="figure"><h3>Jobs</h3><table class="t"><thead><tr><th>Kind</th><th class="r">Done</th><th class="r">Retried</th></tr></thead><tbody>' + V.kinds.map(function (k) { return '<tr><td class="num">' + esc(k.kind) + '</td><td class="r">' + k.done + '</td><td class="r">' + (k.retried || "·") + "</td></tr>"; }).join("") + "</tbody></table>" +
      '<h3 style="margin-top:16px">Failures</h3>' + V.notable.map(function (j) { return '<div class="jr"><span class="num">#' + j.id + " " + esc(j.kind) + " " + esc(j.what || "") + '</span> · done on attempt ' + j.attempts + '<div class="small">' + esc(j.at) + ": " + esc(j.error) + ". Retried after 5 minutes" + (j.kind === "memo.post" ? " with the same message id, so the team saw the memo once." : " with the same key, so the day was counted once.") + "</div></div>"; }).join("") +
      '<h3 style="margin-top:16px">Settings</h3><table class="t"><tbody>' + Object.keys(V.settings).map(function (k) { return '<tr><td class="num">' + k + '</td><td class="num">' + esc(V.settings[k]) + "</td></tr>"; }).join("") + "</tbody></table></div>";
    h += '<div class="figure"><h3>Who may do what</h3><table class="t mx"><thead><tr><th>Permission</th>' + R.roles.map(function (r) { return '<th class="c">' + esc(r) + "</th>"; }).join("") + "</tr></thead><tbody>" + Object.keys(R.actions).map(function (p) { return '<tr><td class="num">' + esc(p) + "</td>" + R.actions[p].map(function (x) { return '<td class="c">' + (x ? '<span class="yes">●</span>' : '<span class="small">·</span>') + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table>" +
      '<h3 style="margin-top:16px">Integrations</h3><table class="t"><tbody>' + V.integrations.map(function (a) { return "<tr><td><b>" + esc(a.name) + "</b></td><td>" + a.mode + '</td><td class="r">' + a.calls + '</td><td class="small num">' + esc(a.env.join(" ")) + "</td></tr>"; }).join("") + "</tbody></table></div></div>";
    h += '<div class="figure"><h3>Audit log, newest first</h3><div class="audit">' + V.audit.slice(0, 16).map(function (e) {
      var d = e.detail || {}, extra = d.why || d.error || d.verdict || d.decision || (d.to !== undefined ? String(d.to) : "") || (d.until_day ? "runs on to day " + d.until_day : "");
      return '<div class="arow"><span class="num small">' + esc(e.at) + '</span><span class="act' + (e.action === "refused" ? " no" : "") + '">' + esc(e.action) + "</span><span>" + esc(U[e.actor] ? U[e.actor].name : e.actor) + (e.target ? ' <span class="small">' + esc(e.target) + "</span>" : "") + (extra ? '<div class="small">' + esc(String(extra).slice(0, 110)) + "</div>" : "") + '</span><span class="num small">' + esc(e.hash) + "</span></div>";
    }).join("") + "</div></div>";
    h += '<div class="figure"><h3>Structured logs</h3><pre class="logs">' + V.logs.slice(-14).map(function (l) { return esc(JSON.stringify(l)); }).join("\n") + "</pre></div>";
    $("#view").innerHTML = h;
  }

  /* ------------------------------------------------------------ routing and events */
  function render() {
    var parts = ((location.hash.slice(1) || "registry").split("?")[0]).split("/");
    S.view = parts[0] === "exp" ? "exp" : ["registry", "planner", "rules", "evals", "monitor", "admin"].indexOf(parts[0]) >= 0 ? parts[0] : "registry";
    if (S.view === "exp") S.id = parts[1];
    chrome();
    ({ registry: renderRegistry, exp: renderExp, planner: renderPlanner, rules: renderRules, evals: renderEvals, monitor: renderMonitor, admin: renderAdmin })[S.view]();
  }
  window.addEventListener("hashchange", function () { render(); window.scrollTo(0, 0); });
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-user],[data-act]"); if (!t) return;
    if (t.dataset.user) { S.user = t.dataset.user; toast("Now reading as " + name(S.user) + ", " + D.people[S.user].title + "."); return render(); }
    var it = item(S.id), st = it && ST[it.e.id], act = t.dataset.act;
    if (act === "submit") { st.state = "submitted"; toast("Submitted to " + name("jonah") + "."); }
    if (act === "sign") {
      var dec = $("#dec").value, why = $("#why").value.trim();
      if (dec !== it.a.verdict && why.split(/\s+/).length < 5) return toast("Going against the analysis needs a reason of at least a sentence.");
      if (it.a.verdict === "invalid" && dec === "ship") return toast("An invalid test can’t be shipped on its result. Fix the split and rerun.");
      st.decision = { by: S.user, decision: dec, reason: why, override: dec !== it.a.verdict }; st.state = "signed"; toast("Signed off: " + D.verdicts[dec] + ".");
    }
    if (act === "post") {
      if (!posts.some(function (x) { return x.id === it.e.id; })) {
        var d = st.decision, text = D.verdicts[d.decision] + " · " + it.e.name + "\n" + it.memo.use.body + (d.override ? "\nDecision differs from the analysis (" + it.a.label + "). " + name(d.by) + ": " + d.reason : "");
        posts.push({ id: it.e.id, text: text });
      }
      st.state = "published"; toast("Posted to #growth-experiments.");
    }
    render();
  });
  document.addEventListener("input", function (e) {
    var t = e.target;
    if (t.dataset.stop) { S.stop[t.dataset.stop] = +t.value; var y = window.scrollY; renderExp(); window.scrollTo(0, y); var el = document.querySelector('[data-stop="' + t.dataset.stop + '"]'); if (el) el.focus(); return; }
    if (t.dataset.plan) { S.plan[t.dataset.plan] = +t.value; var y2 = window.scrollY; renderPlanner(); window.scrollTo(0, y2); var el2 = document.querySelector('[data-plan="' + t.dataset.plan + '"]'); if (el2) el2.focus(); }
  });
  document.addEventListener("change", function (e) { if (e.target.dataset.plan) { S.plan[e.target.dataset.plan] = +e.target.value; renderPlanner(); } });
  // Links can open a state for screenshots: #exp/E-103?stop=5 puts the slider on day 5; ?as=jonah
  var qs = {}; (location.hash.split("?")[1] || "").split("&").forEach(function (kv) { var p = kv.split("="); if (p[0]) qs[p[0]] = p[1] || "1"; });
  if (qs.as && D.people[qs.as]) S.user = qs.as;
  if (qs.stop) { var id = (location.hash.match(/exp\/(E-\d+)/) || [])[1]; if (id) S.stop[id] = +qs.stop; }
  render();
})();
