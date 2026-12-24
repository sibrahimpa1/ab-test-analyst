/* Overview: how the year is going and what waits for this person. Tests: every result as a card with its gauge. */
var ALERT = { srm: "Traffic split broken", look: "Past its boundary", guardrail: "Refund rate up" };
function waiting() {
  var out = [];
  D.items.forEach(function (it) {
    var st = stage(it), id = it.e.id;
    openAlerts(id).forEach(function (a) { if (can("experiment.pause")) out.push([it, ALERT[a.kind]]); });
    if (st === "submit" && can("decision.submit")) out.push([it, null]);
    if (st === "sign" && can("decision.sign") && !(S.pending && S.pending.id === id)) out.push([it, null]);
  });
  return out;
}
function isLive(it) { var st = stage(it); return st === "running" || st === "paused"; }
function gaugeOf(it, tone) { var r = it.a.best.res; return { v: r.rel, lo: r.rel_ci[0], hi: r.rel_ci[1], tone: tone || toneOf(isLive(it) ? "running" : verdictOf(it)) }; }
function failed(it) { return it.a.checks.filter(function (c) { return !c.ok && !(isLive(it) && c.id === "power"); }); }
function resultCard(it) {
  var st = stage(it), live = isLive(it), bad = failed(it), share = Math.min(1, it.a.have / it.a.need), mine = waiting().some(function (x) { return x[0] === it; });
  return '<article class="card res"><div class="top">' + (live ? stageBadge(st) : verdict(verdictOf(it))) + (live ? badge("Day " + it.a.days) : mine ? badge(STAGE[st], "accent", STEP[st][1]) : badge(STAGE[st], "line")) + "</div>" +
    '<div><h3><a href="#exp/' + it.e.id + '">' + esc(it.e.name) + '</a></h3><span class="sub">' + it.e.id + ", " + esc(it.e.area) + "</span></div>" +
    (it.a.days ? chart(gauge(gaugeOf(it))) : '<div class="none">No users yet</div>') +
    '<div class="foot"><div class="row"><span>' + int(it.a.have) + " users per variant</span><span>" + Math.round(share * 100) + "%</span></div>" + meter(share) +
    '<div class="row"><span>' + (bad.length ? badge(bad.map(function (c) { return CHECK[c.id][0]; }).join(", "), "bad", "x") : badge("Checks pass", "good", "check")) + "</span></div></div></article>";
}
var ORDER = { paused: 0, running: 1, reading: 1, submit: 2, sign: 3, signed: 4, posted: 5 };
function sorted(items) { return items.slice().sort(function (a, b) { return ORDER[stage(a)] - ORDER[stage(b)] || (a.e.id < b.e.id ? 1 : -1); }); }

var SHOW = [["", "All"], ["live", "Running"], ["open", "To decide"], ["ship", "Ship it"], ["dont_ship", "Don\u2019t ship"], ["no_win", "No winner"], ["keep_running", "Keep running"], ["invalid", "Invalid"]];
function matches(it, key) { var st = stage(it); return !key || (key === "live" ? isLive(it) : key === "open" ? st === "submit" || st === "sign" : !isLive(it) && verdictOf(it) === key); }
function deskRows() {
  var q = S.q.trim().toLowerCase();
  var hits = sorted(D.items.filter(function (it) { return matches(it, S.show) && (!q || (it.e.id + " " + it.e.name + " " + it.e.area).toLowerCase().indexOf(q) >= 0); }));
  if (!hits.length) return '<div class="card">' + empty("search", "No tests match", '<button class="btn sm" data-act="clear">Clear filters</button>') + "</div>";
  return '<div class="grid g3">' + hits.map(resultCard).join("") + "</div>";
}
function viewTests() {
  var h = pageHead("Tests", D.items.length + " tests, " + plural(D.items.filter(isLive).length, "running", "running"),
    '<a class="btn" href="#read">' + ico("upload") + 'Read a CSV</a><label class="search"><span class="vh">Search tests</span>' + ico("search") + '<input id="q" class="field" type="search" placeholder="Search" value="' + esc(S.q) + '" data-in="q"></label>');
  h += '<div><div class="seg" role="group" aria-label="Show">' + SHOW.map(function (s) {
    var n = D.items.filter(function (it) { return matches(it, s[0]); }).length;
    return n || s[0] === S.show ? '<button id="show-' + (s[0] || "all") + '" data-act="show" data-k="' + s[0] + '" aria-pressed="' + (s[0] === S.show) + '">' + s[1] + ' <span class="n">' + n + "</span></button>" : "";
  }).join("") + "</div></div>";
  return h + '<h2 class="vh">Results</h2><div id="rows">' + deskRows() + "</div>";
}

function heroCard(w) {
  var x = w[0], live = D.items.filter(isLive)[0], it = x ? x[0] : live || sorted(D.items).slice(-1)[0]; if (!it) return "";
  var st = stage(it), v = verdictOf(it);
  return '<section class="card hero dec"><div class="btns">' + (isLive(it) ? stageBadge(st) : verdict(v)) + (x ? badge(x[1] || STAGE[st]) : "") + "</div>" +
    "<div><h2>" + esc(it.e.name) + '</h2><p class="muted" style="margin-top:6px">' + (isLive(it) ? "Day " + it.a.days + " of " + daysOf(it) : esc(it.e.area) + ", " + plural(it.a.days, "day")) + "</p></div>" +
    (it.a.days ? chart(gauge(gaugeOf(it))) : "") +
    '<a class="btn" href="#exp/' + it.e.id + '">' + (x ? "Review" : "Open") + ico("arrow-right") + "</a></section>";
}
function daysOf(it) { return ((it.exp || {}).extended || {}).until_day || (it.exp || it.e).planned_days; }
function viewDesk() {
  var w = waiting(), p = E.program(D.archive, 0.05), live = D.items.filter(isLive), open = D.items.filter(function (it) { return matches(it, "open"); }), paused = live.filter(function (it) { return stage(it) === "paused"; }).length;
  var clash = calIssues().filter(function (c) { return c.kind !== "wary"; }).length, name = first(who(S.user)), h = pageHead("Overview", w.length ? plural(w.length, "test") + (w.length === 1 ? " needs you, " : " need you, ") + esc(name) : "Nothing waiting for you, " + esc(name),
    '<div class="btns"><a class="btn" href="#read">' + ico("upload") + "Read a CSV</a>" + (can("plan.edit") ? '<a class="btn primary" href="#planner">' + ico("plus") + "Plan a test</a>" : "") + "</div>");
  h += '<div class="grid g4">' + kpi("Running", live.length, paused ? badge(paused + " paused", "warn", "pause") : live.length === 1 ? badge("Day " + live[0].a.days + " of " + daysOf(live[0])) : "", "var(--a1)") +
    kpi("To decide", open.length, w.length ? badge(w.length + " with you", "accent") : "", "#d97706") +
    kpi("Shipped this year", p.shipped, badge("of " + p.tests.length + " tests"), "var(--good)") +
    kpi("Planned", C.draft.length, clash ? badge(plural(clash, "conflict"), "bad", "triangle-alert") : badge("No conflicts", "good", "check"), "var(--a2)") + "</div>";
  h += '<div class="grid g-side stretch"><section class="card"><div class="card-head"><div><div class="label">Conversion added this year</div><div class="value">' + pct(p.expected) + '</div></div><div class="key end"><span><i class="k"></i>Expected</span><span><i class="k soft"></i>Claimed</span><span><i class="k dotr"></i>Holdout</span></div></div>' + chart(yearChart(p, D.holdout, true)) + "</section>" + heroCard(w) + "</div>";
  var rest = w.slice(1), seen = w.map(function (x) { return x[0]; }), show = D.items.filter(function (it) { return seen.indexOf(it) < 0; }).sort(function (a, b) { return isLive(b) - isLive(a) || (a.e.id < b.e.id ? 1 : -1); }).slice(0, 4);
  h += '<div class="grid g-side"><section class="stack"><div class="card-head" style="margin:0">' + chip("flask-conical", "Results") + '<a class="btn sm end" href="#tests">All tests' + ico("arrow-right") + '</a></div><div class="grid g2">' + show.map(resultCard).join("") + "</div></section>" +
    '<section class="card flush needs"><div class="card-head">' + chip("list-checks", "Needs you") + '<span class="muted small">' + (rest.length || "") + "</span></div>" + (rest.length ? '<ul class="list">' + rest.map(function (x) {
      var it = x[0], v = it.a.verdict;
      return "<li>" + tile(x[1] ? "triangle-alert" : MARK[v], x[1] ? "bad" : TONE[v]) + '<div class="grow"><b>' + esc(it.e.name) + '</b><span class="sub">' + esc(x[1] || vname(v)) + '</span></div><a class="btn sm" href="#exp/' + it.e.id + '" aria-label="Review ' + esc(it.e.name) + '">Review</a></li>';
    }).join("") + "</ul>" : empty("check", w.length ? "Nothing else waiting" : "Nothing waiting")) + "</section></div>";
  return h;
}
