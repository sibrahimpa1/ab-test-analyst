/* One test: the lift, who it worked for, what overlapped, the checks, and the decision. */
var CHECK = { // id: [name, short value]
  srm: ["Traffic split", function (a, c) { return "p " + pv(c.detail.p); }],
  power: ["Sample size", function (a, c) { return !c.ok && a.have >= a.need ? plural(a.days, "day") : Math.round(a.have / a.need * 100) + "%"; }],
  multiple: ["Comparisons", function (a) { return a.comparisons.length + " adjusted"; }],
  peeking: ["Stopping", function (a, c) { return (c.detail || {}).safety ? "On the alert" : c.ok ? "As planned" : "Early"; }],
  novelty: ["Novelty", function (a) { return a.novelty ? pct(a.novelty.early, 0) + ", then " + pct(a.novelty.late, 0) : "Too early"; }],
  guardrail: ["Refund rate", function (a) { var g = a.guardrails.reduce(function (x, y) { return y.rel > x.rel ? y : x; }); return pct(g.rel, 0); }],
  balance: ["Visits before", function (a, c) { return "p " + pv(c.detail.p); }],
  mix: ["Traffic mix", function (a, c) { return c.ok ? "Stable" : "Shifted"; }]
};
function sig(c) { return c.significant ? (c.res.rel > 0 ? "ship" : "dont") : "soft"; }
function readout(it) {
  var s = it.a.series, n = S.stop[it.e.id] || s.length, x = s[n - 1], naive = x.p < D.settings.alpha, look = ((it.a.looks || {}).done || []).find(function (k) { return k.day === n && k.crossed; }), full = x.have >= it.a.need && n >= 7, safe = x.seq_p < D.settings.alpha;
  return "<b>Day " + n + "</b><span>" + pct(x.rel) + "</span><span>p " + pv(x.p) + "</span><span>always valid p " + pv(x.seq_p) + "</span>" +
    (look ? badge("Past its boundary", "good", "check") : full ? badge("Full sample", "good", "check") : naive && !safe ? badge("Too early to call", "bad", "triangle-alert") : naive ? badge("Holds", "good", "check") : badge("No difference yet"));
}
function secLift(it) {
  var n = it.a.series.length; if (!n) return "";
  var k = S.stop[it.e.id] || n;
  return '<section class="card"><div class="card-head">' + chip("chart-line", "Lift by day") + '<div class="key end"><span><i class="k band"></i>95% interval</span><span><i class="k dotw"></i>p under ' + D.settings.alpha + '</span></div></div><div id="lift">' + chart(liftChart(it)) + "</div>" +
    '<div class="well scrub"><label for="stop">Stop on day</label><input id="stop" type="range" min="1" max="' + n + '" value="' + k + '" data-in="stop"><div id="read" class="now-at">' + readout(it) + "</div></div></section>";
}
function plotRow(name, sub, o, right) { return '<tr><td class="name"><b>' + name + "</b>" + (sub ? '<span class="sub">' + sub + "</span>" : "") + '</td><td class="plot">' + chart(bar(o)) + "</td>" + right + "</tr>"; }
function secCompare(it) {
  if (!it.a.comparisons.length) return '<section class="card">' + empty("users", "No users since the restart") + "</section>";
  var a = it.a, rows = a.comparisons, dom = domain(rows.map(function (c) { return c.res.rel_ci; }).concat(a.mix && a.mix.moved ? [a.mix.pooled.rel_ci] : []), -0.05, 0.05), multi = it.e.variants.length > 2;
  function r(c, res, sub, tone, p) { return plotRow(esc((multi ? c.variant + ", " : "") + (multi ? c.metric.toLowerCase() : c.metric)), sub, { dom: dom, lo: res.rel_ci[0], hi: res.rel_ci[1], v: res.rel, tone: tone, tip: c.metric + ": " + pct(res.rel) + " (" + pct2(res.rel_ci) + ")" }, '<td class="r" data-h="Lift"><b>' + pct(res.rel) + '</b></td><td class="r" data-h="p">' + p + "</td>"); }
  var h = "";
  rows.forEach(function (c) {
    var money = c.metric !== "Conversion rate", f = function (x) { return money ? "\u20ac" + x.toFixed(2) : rate(x); };
    h += r(c, c.res, f(c.res.control) + " to " + f(c.res.treatment), sig(c), pv(c.p_adj));
    if (c.cuped && !multi) h += r({ metric: money ? "Revenue, less noise" : "Conversion, less noise" }, c.cuped, Math.round(c.cuped.reduction * 100) + "% of the variance explained by earlier visits", "soft", pv(c.cuped.p));
  });
  if (a.mix && a.mix.moved) h += r({ metric: "Plain totals" }, a.mix.pooled, "Split changed during the test, so not used", "warn", pv(a.mix.pooled.p));
  return '<section class="card flush"><div class="card-head">' + chip("layers", "Comparisons") + '</div><table class="t"><thead><tr><th>Metric</th><th><span class="vh">95% interval</span></th><th class="r">Lift</th><th class="r"><abbr title="Main rows are adjusted for the number of comparisons (Holm)">p</abbr></th></tr></thead><tbody>' + h + '</tbody><tfoot><tr><td></td><td class="plot">' + chart(axis(dom, function (v) { return pct(v, 0); })) + "</td><td></td><td></td></tr></tfoot></table></section>";
}
function secSegments(it) {
  var s = it.a.segments; if (!s) return '<section class="card">' + empty("users", "No users to split yet") + "</section>";
  var arms = it.e.variants.slice(1), arm = S.seg[it.e.id] || arms[0], gs = s.groups.filter(function (g) { return g.variant === arm; });
  var dom = domain([].concat.apply([], gs.map(function (g) { return g.levels.map(function (l) { return l.res.rel_ci; }); })), -0.05, 0.05);
  var h = '<section class="card flush"><div class="card-head">' + chip("users", "Segments") + '<span class="muted small">' + s.looked_at + " looked at, " + s.lucky + " under " + D.settings.alpha + ", " + s.found + " after adjusting</span>" +
    (arms.length > 1 ? '<div class="seg end" role="group" aria-label="Variant">' + arms.map(function (v, i) { return '<button id="arm-' + i + '" data-act="arm" data-i="' + i + '" aria-pressed="' + (v === arm) + '">' + esc(v) + "</button>"; }).join("") + "</div>" : "") + "</div>";
  h += '<table class="t"><thead><tr><th>Segment</th><th><span class="vh">95% interval</span></th><th class="r">Measured</th><th class="r"><abbr title="Pulled toward the overall lift by as much as the segments agree with each other">Expected</abbr></th></tr></thead>';
  gs.forEach(function (g) {
    h += '<tbody><tr class="grp"><th colspan="4" scope="rowgroup">' + esc(g.dim) + (g.differs ? badge("Really differs, p " + pv(g.het_adj), "warn") : "") + "</th></tr>" + g.levels.map(function (l) {
      return plotRow(esc(l.level), int(l.users) + " users", { dom: dom, lo: l.res.rel_ci[0], hi: l.res.rel_ci[1], v: l.res.rel, ring: l.shrunk, tone: sig(l), tip: l.level + "\nmeasured " + pct(l.res.rel) + " (" + pct2(l.res.rel_ci) + ")\nexpected " + pct(l.shrunk) + "\nadjusted p " + pv(l.p_adj) },
        '<td class="r" data-h="Measured">' + pct(l.res.rel) + '</td><td class="r" data-h="Expected"><b>' + pct(l.shrunk) + "</b></td>");
    }).join("") + "</tbody>";
  });
  return h + '<tfoot><tr><td></td><td class="plot">' + chart(axis(dom, function (v) { return pct(v, 0); })) + '</td><td></td><td></td></tr></tfoot></table><div class="key under"><span><i class="k dotk"></i>Measured</span><span><i class="k ringk"></i>Expected</span></div></section>';
}
function secOverlap(it) {
  var id = it.e.id, xs = D.overlaps.filter(function (o) { return o.a === id || o.b === id; });
  if (!xs.length) return '<section class="card">' + empty("layers", "No other test ran on the same visitors") + "</section>";
  xs = xs.slice().sort(function (a, b) { return a.p - b.p; });
  return '<section class="card flush"><div class="card-head">' + chip("layers", "Overlapping tests") + '</div><table class="t"><thead><tr><th>Test</th><th>Together</th><th>Effect on this test</th><th class="r"><abbr title="Chance of a gap this large if the two effects simply add up, adjusted for the pairs compared">p</abbr></th></tr></thead><tbody>' + xs.map(function (o) {
    var other = o.a === id ? o.b : o.a, arms = o.a === id ? o.inside : o.across;
    return '<tr><td class="name"><a href="#exp/' + other + '">' + esc(item(other).e.name) + '</a><span class="sub">' + other + '</span></td><td data-h="Together">' + o.days + ' days</td><td class="wide">' + (o.found ? badge("Changed it", "bad", "triangle-alert") + '<span class="sub" style="margin-top:4px">' + arms.map(function (x) { return esc(x.arm) + " " + pct(x.res.rel, 0); }).join(", ") + "</span>" : badge("None found")) + '</td><td class="r" data-h="p">' + pv(o.p_adj) + "</td></tr>";
  }).join("") + "</tbody></table></section>";
}
function secDaily(it) {
  var d = it.daily, v = it.e.variants, h = "", c = it.checks;
  if (v.length === 2 && d.length > 1) {
    var share = d.map(function (x) { return x.users[1] / ((x.users[0] + x.users[1]) || 1); }), lo = Math.min(0.44, Math.min.apply(null, share) - 0.03), wide = lo < 0.4;
    h += '<section class="card"><h2>Share seeing ' + esc(v[1]) + "</h2>" + chart(dayLine({ days: d.map(function (x) { return x.date; }), lines: [share], y: [wide ? 0 : lo, wide ? 0.6 : 0.56], ticks: wide ? [0, 0.2, 0.4, 0.6] : [0.45, 0.5, 0.55], fmt: function (t) { return Math.round(t * 100) + "%"; }, tip: function (i) { return (share[i] * 100).toFixed(1) + "% of " + int(d[i].users[0] + d[i].users[1]); }, aria: "Share of users in the variant by day" })) + "</section>";
  }
  if (c.length > 1) {
    var days = c.map(function (x) { return x.date; }), marks = [], back = c.findIndex(function (x, i) { return i && x.day < c[i - 1].day; });
    if (back > 0) marks.push([back, "Restarted"]);
    h += '<section class="card"><h2>Split check</h2>' + chart(dayLine({ days: days, lines: [c.map(function (x) { return x.srm_p; })], y: [1e-8, 1], log: true, ticks: [1, 1e-4, 1e-8], fmt: function (t) { return t === 1 ? "1" : "1e\u2212" + Math.round(-Math.log10(t)); }, limit: D.service.srm_p, limitText: "Alert under " + D.service.srm_p, under: true, marks: marks, markY: 146, tip: function (i) { return "split p " + (c[i].srm_p < 0.001 ? c[i].srm_p.toExponential(1) : c[i].srm_p.toFixed(3)); }, aria: "Traffic split p-value by day" })) + "</section>";
    h += '<section class="card"><div class="card-head" style="margin:0"><h2>Refund rate check</h2><div class="key end"><span><i class="k"></i>Always valid</span><span><i class="k soft"></i>Plain</span></div></div>' + chart(dayLine({ days: days, lines: [c.map(function (x) { return x.g_seq_p; }), c.map(function (x) { return x.g_p; })], y: [1e-4, 1], log: true, ticks: [1, 0.01, 1e-4], fmt: String, limit: D.service.guardrail_alpha, limitText: "Alert under " + D.service.guardrail_alpha, under: true, marks: [], tip: function (i) { return "refunds " + pct(c[i].g_rel, 0) + "\nalways valid p " + pv(c[i].g_seq_p) + "\nplain p " + pv(c[i].g_p); }, aria: "Refund rate p-values by day" })) + "</section>";
  }
  return h ? '<div class="minis">' + h + "</div>" : '<section class="card">' + empty("chart-line", "Nothing to draw yet") + "</section>";
}
function memoHTML(it) {
  var m = it.memo, d = it.decision;
  if (!m) return "<h2>" + esc(it.a.why || "No users yet.") + "</h2>";
  return "<h2>" + (m.held_back ? esc(vname(m.use.verdict)) : esc(m.use.headline)) + "</h2><p>" + esc(m.use.body.replace(it.e.name + ". ", "")) + "</p>" +
    (d && d.override ? '<p class="t-bad">' + esc(who(d.signed_by)) + " decided against the analysis: " + esc(d.override_reason) + "</p>" : "") +
    '<div class="btns">' + badge(m.use.written_by === "model" ? "Drafted by Claude, numbers checked" : m.use.written_by === "sample" ? "Sample memo, numbers checked" : "Written by code", "", "file-text") + "</div>" +
    (m.held_back && m.draft ? "<details><summary>" + ico("chevron-down") + (m.draft.written_by === "model" ? "Claude\u2019s draft" : "The sample draft") + " was held back</summary><ul>" + m.problems.map(function (p) { return "<li>" + esc(p) + "</li>"; }).join("") + "</ul><blockquote><b>" + esc(m.draft.headline) + "</b> " + esc(m.draft.body) + "</blockquote></details>" : "");
}
function reasonForm(kind, id, name, hint, icon, open) {
  var typed = S.notes[id + ":" + kind] || "";
  return '<details class="ask" name="ask"' + (open || typed ? " open" : "") + '><summary class="btn' + (kind === "stop" ? " quiet" : "") + '">' + ico(icon) + name + '</summary><form data-form="' + kind + '" data-id="' + id + '"><label for="r-' + kind + '">' + hint + '</label><input id="r-' + kind + '" class="field" name="reason" required maxlength="300" data-in="note" data-note="' + kind + '" value="' + esc(typed) + '" autocomplete="off"><button class="btn">' + name + "</button></form></details>";
}
function facts(rows) { return '<dl class="facts">' + rows.map(function (x) { return "<div><dt>" + x[0] + "</dt><dd>" + x[1] + "</dd></div>"; }).join("") + "</dl>"; }
function decide(it) {
  var d = it.decision, st = stage(it), id = it.e.id, a = it.a, h = "", live = isLive(it);
  h += '<div class="btns">' + (live ? stageBadge(st) : badge(STAGE[st], "", STEP[st][1])) + '</div><h2 style="font-size:26px">' + (live ? "Day " + a.days + " of " + daysOf(it) : esc(vname(verdictOf(it)))) + "</h2>";
  openAlerts(id).forEach(function (x) {
    h += '<p class="alert">' + ico("triangle-alert") + "<span>" + (x.kind === "srm" ? "Split broken on day " + x.day + (x.where ? ": users missing on " + esc(x.where.level) : "") : x.kind === "look" ? "Past its boundary at look " + x.look : "Refund rate " + pct(x.rel, 0) + " on day " + x.day) + "</span></p>";
  });
  if (live) {
    var k = a.looks, x = it.exp, rows = [], asks = "";
    if (k && k.next) rows.push(["Next look", "day " + k.next + ", z " + (k.ahead.find(function (y) { return y.t > k.t + 1e-9; }) || { bound: 0 }).bound.toFixed(2)], ['<abbr title="If the true lift is the one the test was planned for">Chance to win</abbr>', Math.round(k.chance * 100) + "%"]);
    if (x.set_aside) rows.push(["Set aside", plural(x.set_aside, "day")]);
    if (st === "paused") rows.push(["Paused by", esc(who(x.paused_by))], ["Why", esc(x.pause_reason)]);
    h += meter(a.days / daysOf(it));
    if (st === "running" && can("experiment.pause")) asks += reasonForm("pause", id, "Pause", "Why pause?", "pause");
    if (st === "paused" && can("experiment.restart")) asks += reasonForm("restart", id, "Restart", "What was fixed?", "play", true);
    if (can("experiment.stop")) asks += reasonForm("stop", id, "Stop for good", "Why stop?", "octagon-x");
    return h + (asks ? '<div class="asks">' + asks + "</div>" : "") + (rows.length ? facts(rows) : "");
  }
  if (!d) return h + '<p class="muted">The analysis is on its way.</p>';
  if (S.pending && S.pending.id === id) h += "<p>Signing as <b>" + esc(vname(S.pending.body.decision)) + '</b></p><button class="btn" data-act="undo-sign">' + ico("undo-2") + "Undo</button>";
  else if (st === "submit") h += can("decision.submit") ? '<button class="btn" data-act="submit">Submit to ' + esc(first(holder("decision.sign"))) + ico("arrow-right") + "</button>" : '<p class="muted">With ' + esc(holder("decision.submit")) + "</p>";
  else if (st === "sign" && can("decision.sign")) {
    var pick = S.sign[id] || { decision: a.verdict, reason: "" };
    h += '<form data-form="sign" data-id="' + id + '"><fieldset><legend>Decision</legend><div class="picks">' + Object.keys(D.verdicts).filter(function (v) { return v !== "running" && !(a.verdict === "invalid" && v === "ship"); }).map(function (v) { return '<label class="pick"><input type="radio" id="dec-' + v + '" name="decision" value="' + v + '" data-in="dec"' + (v === pick.decision ? " checked" : "") + ">" + ico(MARK[v]) + esc(vname(v)) + "</label>"; }).join("") + "</div></fieldset>" +
      '<div id="whybox" class="f"' + (pick.decision === a.verdict ? " hidden" : "") + '><label for="why">Reason, shown in the post</label><textarea id="why" class="field" name="reason" rows="3" maxlength="1000" data-in="why">' + esc(pick.reason) + '</textarea></div><button class="btn">' + ico("pen-line") + "Sign and post</button></form>";
  } else if (st === "sign") h += '<p class="muted">With ' + esc(holder("decision.sign")) + "</p>" + (can("decision.submit") ? '<button class="btn quiet" data-act="withdraw">' + ico("undo-2") + "Withdraw</button>" : "");
  return h + facts([["Read", d.analysed_at, null], ["Submitted", d.submitted_at, d.submitted_by], ["Signed", d.signed_at, d.signed_by], ["Posted", d.posted_at, null]].filter(function (x) { return x[1]; }).map(function (x) { return [x[0], esc(x[1]) + (x[2] ? ", " + esc(first(who(x[2]))) : "")]; }));
}
var PARTS = { "": ["Result", function (it) { return secLift(it) + secCompare(it); }], segments: ["Segments", secSegments], overlaps: ["Overlaps", secOverlap], days: ["Day by day", secDaily] };
function viewExp() {
  var it = item(S.id);
  if (!it) return '<div class="card solo">' + empty("search", "No test " + esc(S.id), '<a class="btn" href="#tests">All tests</a>') + "</div>";
  var a = it.a, e = it.e, b = a.best, r = b.res, live = isLive(it), last = it.daily.length ? it.daily[it.daily.length - 1].date : e.start, part = own(PARTS, S.sub) ? S.sub : "", ok = a.checks.filter(function (c) { return c.ok; }).length;
  var h = '<header class="head"><a class="back" href="#tests" aria-label="All tests">' + ico("arrow-left") + '</a><div class="grow"><h1>' + esc(e.name) + "</h1><p>" + esc(e.hypothesis) + "</p></div></header>";
  h += '<div class="exp"><section class="card a-res"><div class="read"><div>' + (a.days ? chart(gauge(gaugeOf(it))) : '<div class="empty">' + tile("users", "accent") + "<p>No users yet</p></div>") + '</div><div class="memo"><div class="tags">' + badge(e.id, "line") + badge(e.area, "line") + badge(dshort(e.start) + " to " + dshort(last), "line") + badge(who(e.owner), "line") + "</div>" + memoHTML(it) + "</div></div>" +
    '<dl class="wells"><div class="well"><dt>' + esc(e.variants[0]) + "</dt><dd>" + (a.days ? rate(r.control) : "\u2013") + '</dd></div><div class="well"><dt>' + esc(b.variant) + "</dt><dd>" + (a.days ? rate(r.treatment) : "\u2013") + '</dd></div><div class="well"><dt>Adjusted p</dt><dd>' + (a.days && b.p_adj != null ? pv(b.p_adj) : "\u2013") + '</dd></div><div class="well"><dt>Users per variant</dt><dd>' + int(a.have) + ' <span class="muted small">of ' + int(a.need) + "</span>" + meter(a.have / a.need) + "</dd></div></dl></section>";
  h += '<section class="card hero dec a-dec" aria-label="' + (live ? "Run" : "Decision") + '">' + decide(it) + "</section>";
  h += '<div class="stack a-main"><nav class="seg" aria-label="Parts of the result" style="justify-self:start">' + Object.keys(PARTS).map(function (k) { return '<a id="part-' + (k || "result") + '" href="#exp/' + e.id + (k ? "/" + k : "") + '"' + (k === part ? ' aria-current="page"' : "") + ">" + PARTS[k][0] + "</a>"; }).join("") + "</nav>" + PARTS[part][1](it) + "</div>";
  h += '<section class="card flush checks a-side"><div class="card-head">' + chip("shield-check", "Checks") + '<span class="muted small">' + ok + " of " + a.checks.length + "</span></div>" + a.checks.map(function (c) {
    var k = CHECK[c.id], wait = live && c.id === "power";
    return '<details class="' + (c.ok || wait ? "" : "fail") + '"><summary>' + tile(c.ok ? "check" : wait ? "hourglass" : "x", c.ok ? "good" : wait ? "accent" : "bad") + '<span class="nm">' + k[0] + '<span class="vh">' + (c.ok ? ", passes" : wait ? ", not yet" : ", fails") + '</span></span><span class="vl num">' + esc(k[1](a, c)) + "</span></summary><p>" + esc(c.text) + "</p></details>";
  }).join("") + "</section></div>";
  return h;
}
