/* One test: the lift, who it worked for, what overlapped, the checks, and the decision. */
var CHECK = { // id: [name, short value]
  srm: ["Traffic split", function (a, c) { return "p " + pv(c.detail.p); }],
  power: ["Sample size", function (a) { return Math.round(a.have / a.need * 100) + "%"; }],
  multiple: ["Comparisons", function (a) { return a.comparisons.length + " adjusted"; }],
  peeking: ["Stopping", function (a, c) { return (c.detail || {}).safety ? "On the alert" : c.ok ? "As planned" : "Early"; }],
  novelty: ["Novelty", function (a) { return a.novelty ? pct(a.novelty.early, 0) + ", then " + pct(a.novelty.late, 0) : "Too early"; }],
  guardrail: ["Refund rate", function (a) { var g = a.guardrails.reduce(function (x, y) { return y.rel > x.rel ? y : x; }); return pct(g.rel, 0); }],
  balance: ["Visits before", function (a, c) { return "p " + pv(c.detail.p); }],
  mix: ["Traffic mix", function (a, c) { return c.ok ? "Stable" : "Shifted"; }]
};
function sig(c) { return c.significant ? (c.res.rel > 0 ? "ship" : "dont") : "soft"; }
function readout(it) {
  var s = it.a.series, n = S.stop[it.e.id] || s.length, x = s[n - 1], naive = x.p < D.settings.alpha, look = ((it.a.looks || {}).done || []).find(function (k) { return k.day === n && k.crossed; }), full = x.have >= it.a.need, safe = x.seq_p < D.settings.alpha;
  return '<b>Day ' + n + "</b><span>" + pct(x.rel) + "</span><span>p " + pv(x.p) + "</span><span>always valid p " + pv(x.seq_p) + "</span>" +
    (look ? '<span class="v-ship">Past its boundary</span>' : full ? "<span>Full sample</span>" : naive && !safe ? '<span class="bad">Too early to call</span>' : naive ? '<span class="v-ship">Holds</span>' : "<span>No difference yet</span>");
}
function secLift(it) {
  var n = it.a.series.length; if (!n) return "";
  var k = S.stop[it.e.id] || n;
  return "<section><h2>Lift by day</h2>" + '<div id="lift">' + chart(liftChart(it)) + '</div><p class="key"><i class="k band"></i>95% interval <i class="k dotw"></i>p under ' + D.settings.alpha + "</p>" +
    '<div class="scrub"><label for="stop">Stop on day</label><input id="stop" type="range" min="1" max="' + n + '" value="' + k + '" data-in="stop"><div id="read" class="read">' + readout(it) + "</div></div></section>";
}
function plotRow(name, sub, o, right) { return '<tr><td class="name">' + name + (sub ? '<span class="sub">' + sub + "</span>" : "") + '</td><td class="plot">' + chart(bar(o)) + "</td>" + right + "</tr>"; }
function secCompare(it) {
  if (!it.a.comparisons.length) return '<section><p class="empty">No users since the restart.</p></section>';
  var a = it.a, rows = a.comparisons, dom = domain(rows.map(function (c) { return c.res.rel_ci; }).concat(a.mix && a.mix.moved ? [a.mix.pooled.rel_ci] : []), -0.05, 0.05), multi = it.e.variants.length > 2;
  function r(c, res, sub, tone, p) { return plotRow(esc((multi ? c.variant + ", " : "") + c.metric.toLowerCase()).replace(/^./, function (x) { return x.toUpperCase(); }), sub, { dom: dom, lo: res.rel_ci[0], hi: res.rel_ci[1], v: res.rel, tone: tone, tip: c.metric + ": " + pct(res.rel) + " (" + pct2(res.rel_ci) + ")" }, '<td class="r" data-h="Lift"><b>' + pct(res.rel) + '</b></td><td class="r" data-h="p">' + p + "</td>"); }
  var h = "";
  rows.forEach(function (c) {
    var money = c.metric !== "Conversion rate", f = function (x) { return money ? "\u20ac" + x.toFixed(2) : rate(x); };
    h += r(c, c.res, f(c.res.control) + " to " + f(c.res.treatment), sig(c), pv(c.p_adj));
    if (c.cuped && !multi) h += r({ metric: money ? "Revenue, less noise" : "Conversion, less noise" }, c.cuped, Math.round(c.cuped.reduction * 100) + "% of the variance explained by earlier visits", "soft", pv(c.cuped.p));
  });
  if (a.mix && a.mix.moved) h += r({ metric: "Plain totals" }, a.mix.pooled, "Split changed during the test, so not used", "warn", pv(a.mix.pooled.p));
  return '<section><h2>Comparisons</h2><table class="t plots"><thead><tr><th>Metric</th><th class="plot"></th><th class="r">Lift</th><th class="r"><abbr title="Main rows are adjusted for the number of comparisons (Holm)">p</abbr></th></tr></thead><tbody>' + h + "</tbody><tfoot><tr><td></td><td>" + chart(axis(dom, function (v) { return pct(v, 0); })) + "</td><td></td><td></td></tr></tfoot></table></section>";
}
function secSegments(it) {
  var s = it.a.segments; if (!s) return "";
  var arms = it.e.variants.slice(1), arm = S.seg[it.e.id] || arms[0], gs = s.groups.filter(function (g) { return g.variant === arm; });
  var dom = domain([].concat.apply([], gs.map(function (g) { return g.levels.map(function (l) { return l.res.rel_ci; }); })), -0.05, 0.05);
  var h = '<section><div class="bar"><h2>Segments</h2><span class="sub">' + s.looked_at + " looked at, " + s.lucky + " under " + D.settings.alpha + ", " + s.found + " after adjusting</span>" +
    (arms.length > 1 ? '<label class="vh" for="arm">Variant</label><select id="arm" data-in="seg">' + arms.map(function (v) { return "<option" + (v === arm ? " selected" : "") + ">" + esc(v) + "</option>"; }).join("") + "</select>" : "") + "</div>";
  h += '<table class="t plots"><thead><tr><th>Segment</th><th class="plot"></th><th class="r">Measured</th><th class="r"><abbr title="Pulled toward the overall lift by as much as the segments agree with each other">Expected</abbr></th></tr></thead>';
  gs.forEach(function (g) {
    h += '<tbody><tr class="grp"><th colspan="4" scope="rowgroup">' + esc(g.dim) + (g.differs ? ' <span class="flag">Really differs, p ' + pv(g.het_adj) + "</span>" : "") + "</th></tr>" + g.levels.map(function (l) {
      return plotRow(esc(l.level), int(l.users) + " users", { dom: dom, lo: l.res.rel_ci[0], hi: l.res.rel_ci[1], v: l.res.rel, ring: l.shrunk, tone: sig(l), tip: l.level + "\nmeasured " + pct(l.res.rel) + " (" + pct2(l.res.rel_ci) + ")\nexpected " + pct(l.shrunk) + "\nadjusted p " + pv(l.p_adj) },
        '<td class="r" data-h="Measured">' + pct(l.res.rel) + '</td><td class="r" data-h="Expected"><b>' + pct(l.shrunk) + "</b></td>");
    }).join("") + "</tbody>";
  });
  return h + "<tfoot><tr><td></td><td>" + chart(axis(dom, function (v) { return pct(v, 0); })) + '</td><td></td><td></td></tr></tfoot></table><p class="key"><i class="k dotk"></i>Measured <i class="k ringk"></i>Expected</p></section>';
}
function secOverlap(it) {
  var id = it.e.id, xs = D.overlaps.filter(function (o) { return o.a === id || o.b === id; }); if (!xs.length) return "";
  xs = xs.slice().sort(function (a, b) { return a.p - b.p; });
  return '<section><h2>Overlapping tests</h2><table class="t"><thead><tr><th>Test</th><th>Together</th><th>Effect on this test</th><th class="r"><abbr title="Chance of a gap this large if the two effects simply add up, adjusted for the pairs compared">p</abbr></th></tr></thead><tbody>' + xs.map(function (o) {
    var other = o.a === id ? o.b : o.a, arms = o.a === id ? o.inside : o.across;
    return '<tr><td class="name"><a href="#exp/' + other + '">' + esc(item(other).e.name) + '</a><span class="sub">' + other + '</span></td><td data-h="Together">' + o.days + ' days</td><td data-h="Effect">' + (o.found ? '<span class="bad">Changed it</span> ' + arms.map(function (x) { return esc(x.arm) + " " + pct(x.res.rel, 0); }).join(", ") : "None found") + '</td><td class="r" data-h="p">' + pv(o.p_adj) + "</td></tr>";
  }).join("") + "</tbody></table></section>";
}
function secDaily(it) {
  var d = it.daily, v = it.e.variants, h = "", c = it.checks;
  if (v.length === 2 && d.length > 1) {
    var share = d.map(function (x) { return x.users[1] / (x.users[0] + x.users[1]); }), lo = Math.min(0.44, Math.min.apply(null, share) - 0.03), wide = lo < 0.4;
    h += "<div><h3>Share seeing " + esc(v[1]) + "</h3>" + chart(dayLine({ days: d.map(function (x) { return x.date; }), lines: [share], y: [wide ? 0 : lo, wide ? 0.6 : 0.56], ticks: wide ? [0, 0.2, 0.4, 0.6] : [0.45, 0.5, 0.55], fmt: function (t) { return Math.round(t * 100) + "%"; }, tip: function (i) { return (share[i] * 100).toFixed(1) + "% of " + int(d[i].users[0] + d[i].users[1]); }, aria: "Share of users in the variant by day" })) + "</div>";
  }
  if (c.length > 1) {
    var days = c.map(function (x) { return x.date; }), marks = [], back = c.findIndex(function (x, i) { return i && x.day < c[i - 1].day; });
    if (back > 0) marks.push([back, "Restarted"]);
    h += "<div><h3>Split check</h3>" + chart(dayLine({ days: days, lines: [c.map(function (x) { return x.srm_p; })], y: [1e-8, 1], log: true, ticks: [1, 1e-4, 1e-8], fmt: function (t) { return t === 1 ? "1" : "1e\u2212" + Math.round(-Math.log10(t)); }, limit: D.service.srm_p, limitText: "Alert under " + D.service.srm_p, under: true, marks: marks, markY: 118, tip: function (i) { return "split p " + (c[i].srm_p < 0.001 ? c[i].srm_p.toExponential(1) : c[i].srm_p.toFixed(3)); }, aria: "Traffic split p-value by day" })) + "</div>";
    h += '<div><h3>Refund rate check</h3>' + chart(dayLine({ days: days, lines: [c.map(function (x) { return x.g_seq_p; }), c.map(function (x) { return x.g_p; })], y: [1e-4, 1], log: true, ticks: [1, 0.01, 1e-4], fmt: String, limit: D.service.guardrail_alpha, limitText: "Alert under " + D.service.guardrail_alpha, under: true, marks: [], tip: function (i) { return "refunds " + pct(c[i].g_rel, 0) + "\nalways valid p " + pv(c[i].g_seq_p) + "\nplain p " + pv(c[i].g_p); }, aria: "Refund rate p-values by day" })) + '<p class="key"><i class="k ln"></i>Always valid <i class="k ln soft"></i>Plain</p></div>';
  }
  return h ? '<section><h2>Day by day</h2><div class="minis">' + h + "</div></section>" : "";
}
function secMemo(it) {
  var m = it.memo, d = it.decision; if (!m) return "";
  return '<section class="memo"><h2>' + (m.held_back ? "Memo" : esc(m.use.headline)) + "</h2><p>" + esc(m.use.body.replace(it.e.name + ". ", "")) + "</p>" +
    (d && d.override ? '<p class="bad">' + esc(who(d.signed_by)) + " decided against the analysis: " + esc(d.override_reason) + "</p>" : "") +
    '<p class="sub">' + (m.use.written_by === "model" ? "Drafted by Claude, numbers checked" : m.use.written_by === "sample" ? "Sample memo, numbers checked" : "Written by code") + "</p>" +
    (m.held_back && m.draft ? "<details><summary>" + (m.draft.written_by === "model" ? "Claude\u2019s draft" : "The sample draft") + " was held back</summary><ul>" + m.problems.map(function (p) { return "<li>" + esc(p) + "</li>"; }).join("") + "</ul><blockquote><b>" + esc(m.draft.headline) + "</b> " + esc(m.draft.body) + "</blockquote></details>" : "") + "</section>";
}
function reasonForm(kind, id, name, hint) {
  return '<form data-form="' + kind + '" data-id="' + id + '"><label for="r-' + kind + '">' + hint + '</label><input id="r-' + kind + '" name="reason" required maxlength="300" autocomplete="off"><button class="btn' + (kind === "stop" ? " danger" : "") + '">' + name + "</button></form>";
}
function decide(it) {
  var d = it.decision, st = stage(it), id = it.e.id, a = it.a, h = "";
  openAlerts(id).forEach(function (x) {
    h += '<p class="alert">' + (x.kind === "srm" ? "Split broken on day " + x.day + (x.where ? ": users missing on " + esc(x.where.level) : "") : x.kind === "look" ? "Past its boundary at look " + x.look : "Refund rate " + pct(x.rel, 0) + " on day " + x.day) + "</p>";
  });
  if (st === "running" || st === "paused") {
    var k = a.looks, x = it.exp;
    h += '<dl class="facts"><div><dt>Day</dt><dd>' + a.days + " of " + ((x.extended || {}).until_day || x.planned_days) + "</dd></div>" + (k && k.next ? "<div><dt>Next look</dt><dd>day " + k.next + ", z " + (k.ahead.find(function (y) { return y.t > k.t + 1e-9; }) || { bound: 0 }).bound.toFixed(2) + '</dd></div><div><dt><abbr title="If the true lift is the one the test was planned for">Chance to win</abbr></dt><dd>' + Math.round(k.chance * 100) + "%</dd></div>" : "") +
      (x.set_aside ? "<div><dt>Set aside</dt><dd>" + plural(x.set_aside, "day") + '</dd></div>' : "") + "</dl>";
    if (st === "running" && can("experiment.pause")) h += reasonForm("pause", id, "Pause", "Why pause?");
    if (st === "paused") h += can("experiment.restart") ? reasonForm("restart", id, "Restart", "What was fixed?") : '<p class="sub">Paused by ' + esc(who(x.paused_by)) + ": " + esc(x.pause_reason) + "</p>";
    if (can("experiment.stop")) h += reasonForm("stop", id, "Stop for good", "Why stop?");
    return h;
  }
  if (!d) return h + '<p class="empty">Being read.</p>';
  if (S.pending && S.pending.id === id) h += '<p>Signing as <b>' + esc(D.verdicts[S.pending.body.decision]) + '</b>.</p><button class="btn ghost" data-act="undo-sign">Undo</button>';
  else if (st === "submit") h += can("decision.submit") ? '<button class="btn" data-act="submit">Submit to ' + esc(holder("decision.sign").split(" ")[0]) + "</button>" : '<p class="sub">With ' + esc(holder("decision.submit")) + "</p>";
  else if (st === "sign" && can("decision.sign")) {
    var pick = S.sign[id] || { decision: a.verdict, reason: "" };
    h += '<form data-form="sign" data-id="' + id + '"><label for="dec">Decision</label><select id="dec" name="decision" data-in="dec">' + Object.keys(D.verdicts).filter(function (v) { return v !== "running" && !(a.verdict === "invalid" && v === "ship"); }).map(function (v) { return '<option value="' + v + '"' + (v === pick.decision ? " selected" : "") + ">" + esc(D.verdicts[v]) + "</option>"; }).join("") + "</select>" +
      '<div id="whybox"' + (pick.decision === a.verdict ? " hidden" : "") + '><label for="why">Reason, shown in the post</label><textarea id="why" name="reason" rows="3" maxlength="1000" data-in="why">' + esc(pick.reason) + '</textarea></div><button class="btn">Sign and post</button></form>';
  } else if (st === "sign") h += '<p class="sub">With ' + esc(holder("decision.sign")) + "</p>" + (can("decision.submit") ? '<button class="btn ghost" data-act="withdraw">Withdraw</button>' : "");
  var log = [["Read", d.analysed_at, null], ["Submitted", d.submitted_at, d.submitted_by], ["Signed", d.signed_at, d.signed_by], ["Posted", d.posted_at, null]].filter(function (x) { return x[1]; });
  return h + '<dl class="facts">' + log.map(function (x) { return "<div><dt>" + x[0] + "</dt><dd>" + esc(x[1]) + (x[2] ? ", " + esc(who(x[2])) : "") + "</dd></div>"; }).join("") + "</dl>";
}
function viewExp() {
  var it = item(S.id);
  if (!it) return '<h1>No test ' + esc(S.id) + '</h1><p><a href="#registry">Back to the desk</a></p>';
  var a = it.a, e = it.e, b = a.best, st = stage(it), live = st === "running" || st === "paused", last = it.daily.length ? it.daily[it.daily.length - 1].date : e.start;
  var h = '<header class="story"><div>' + (live ? '<span class="stamp v-running">' + STAGE[st] + "</span>" : stamp(verdictOf(it))) + "<h1>" + esc(e.name) + "</h1>" +
    '<p class="sub">' + e.id + ", " + esc(e.area) + ", " + dshort(e.start) + " to " + dshort(last) + ", " + esc(who(e.owner)) + '</p><p class="hyp">' + esc(e.hypothesis) + "</p></div>" +
    '<dl class="figs"><div><dt>' + esc(e.variants.length > 2 ? b.variant : "Conversion") + "</dt><dd>" + (a.days ? pct(b.res.rel) : "None yet") + '</dd></div><div><dt>95% interval</dt><dd class="s">' + (a.days ? pct2(b.res.rel_ci) : "None yet") + '</dd></div><div><dt>Users per variant</dt><dd class="s">' + int(a.have) + " of " + int(a.need) + "</dd></div></dl></header>";
  h += '<div class="art"><div class="main">' + secMemo(it) + secLift(it) + secCompare(it) + secSegments(it) + secOverlap(it) + secDaily(it) + "</div>";
  h += '<aside><section><h2>' + (live ? "Run" : "Decision") + "</h2>" + decide(it) + "</section><section><h2>Checks</h2>" + a.checks.map(function (c) {
    var k = CHECK[c.id], wait = live && c.id === "power";
    return '<details class="check' + (c.ok || wait ? "" : " fail") + '"><summary><span>' + (c.ok ? "\u2713" : wait ? "\u2026" : "\u2715") + "</span><span>" + k[0] + '</span><span class="r">' + esc(k[1](a, c)) + "</span></summary><p>" + esc(c.text) + "</p></details>";
  }).join("") + "</section></aside></div>";
  return h;
}
