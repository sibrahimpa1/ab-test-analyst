/* The desk: what waits for this person, then every test as a results table. */
var DOM = [-0.2, 0.35];
function waiting() {
  var out = [];
  D.items.forEach(function (it) {
    var st = stage(it), id = it.e.id;
    openAlerts(id).forEach(function (a) { if (can("experiment.pause")) out.push([it, a.kind === "srm" ? "Traffic split broken" : a.kind === "look" ? "Past its boundary" : "Refund rate up", "Open"]); });
    if (st === "submit" && can("decision.submit")) out.push([it, null, "Read and submit"]);
    if (st === "sign" && can("decision.sign") && !(S.pending && S.pending.id === id)) out.push([it, null, "Read and sign"]);
  });
  return out;
}
function deskRow(it) {
  var r = it.a.best.res, st = stage(it), v = verdictOf(it), live = st === "running" || st === "paused", bad = it.a.checks.filter(function (c) { return !c.ok; });
  if (live) bad = bad.filter(function (c) { return c.id !== "power"; });
  var tone = v === "ship" ? "ship" : v === "dont_ship" ? "dont" : "soft", share = Math.min(1, it.a.have / it.a.need);
  return '<tr><td class="name"><a href="#exp/' + it.e.id + '">' + esc(it.e.name) + '</a><span class="sub">' + it.e.id + ", " + esc(it.e.area) + "</span></td>" +
    '<td class="vd">' + (live ? '<span class="v v-running">' + STAGE[st] + ", day " + it.a.days + "</span>" : verdict(v)) + "</td>" +
    '<td class="plot">' + (!it.a.days ? "" : chart(bar({ dom: DOM, lo: r.rel_ci[0], hi: r.rel_ci[1], v: r.rel, tone: tone, tip: pct(r.rel) + " (" + pct2(r.rel_ci) + ")\np " + pv(r.p) }))) + '</td><td class="r" data-h="Lift"><b>' + (it.a.days ? pct(r.rel) : "") + "</b></td>" +
    '<td class="r" data-h="Users">' + Math.round(share * 100) + '% <span class="sub">of ' + int(it.a.need) + "</span></td>" +
    '<td data-h="Checks">' + (bad.length ? '<span class="bad">' + esc(bad.map(function (c) { return CHECK[c.id][0]; }).join(", ")) + "</span>" : "All pass") + "</td>" +
    (live ? "<td></td>" : '<td data-h="Status">' + STAGE[st] + "</td>") + "</tr>";
}
function deskRows() {
  var q = S.q.trim().toLowerCase();
  var hits = D.items.filter(function (it) { return (!q || (it.e.id + " " + it.e.name + " " + it.e.area).toLowerCase().indexOf(q) >= 0) && (!S.verdict || verdictOf(it) === S.verdict); });
  var order = { paused: 0, running: 1, submit: 2, sign: 3, signed: 4, posted: 5, reading: 1 };
  hits.sort(function (a, b) { return order[stage(a)] - order[stage(b)] || (a.e.id < b.e.id ? 1 : -1); });
  if (!hits.length) return '<tr><td colspan="7" class="empty">No tests match. <button class="link" data-act="clear">Clear filters</button></td></tr>';
  return hits.map(deskRow).join("");
}
function viewDesk() {
  var w = waiting(), h = '<h1 class="vh">Desk</h1>';
  if (can("decision.submit") || can("decision.sign")) {
    h += '<section class="lead"><h2>For ' + esc(who(S.user).split(" ")[0]) + "</h2>";
    h += w.length ? '<ol class="wait">' + w.map(function (x) {
      var it = x[0], m = it.memo;
      return '<li><a href="#exp/' + it.e.id + '"><span class="head">' + esc(x[1] || m.held_back ? it.e.name : m.use.headline) + '</span><span class="sub">' + (x[1] ? '<span class="bad">' + esc(x[1]) + "</span>" : verdict(it.a.verdict)) + ", " + it.e.id + " " + (x[1] || m.held_back ? "" : esc(it.e.name)) + '</span></a></li>';
    }).join("") + "</ol>" : '<p class="empty">Nothing waiting.</p>';
    h += "</section>";
  }
  h += '<section><div class="bar"><h2>Results</h2><label class="vh" for="q">Search tests</label><input id="q" type="search" placeholder="Search" value="' + esc(S.q) + '" data-in="q">' +
    '<label class="vh" for="fv">Verdict</label><select id="fv" data-in="verdict"><option value="">All verdicts</option>' + Object.keys(D.verdicts).map(function (v) { return '<option value="' + v + '"' + (S.verdict === v ? " selected" : "") + ">" + esc(D.verdicts[v]) + "</option>"; }).join("") + "</select></div>";
  h += '<table class="t desk"><thead><tr><th>Test</th><th>Verdict</th><th class="plot">Conversion, 95% interval</th><th class="r">Lift</th><th class="r">Users</th><th>Checks</th><th>Status</th></tr></thead><tbody id="rows">' + deskRows() + "</tbody></table></section>";
  return h;
}
