/* The year: what the shipped lifts claim, what to expect of them, and what the holdout shows. */
function viewPortfolio() {
  return pageHead("Portfolio", D.archive.length + " tests in 2026", '<div class="card f" style="padding:12px 18px;width:300px;border-radius:16px"><div class="lr"><label for="alpha">Ship when p is under</label><output id="alphav">' + S.alpha.toFixed(2) + '</output></div><input id="alpha" type="range" min="1" max="20" value="' + Math.round(S.alpha * 100) + '" data-in="alpha"></div>') + '<div id="year" class="stack">' + yearHTML() + "</div>";
}
function yearHTML() {
  var p = E.program(D.archive, S.alpha), real = Math.abs(S.alpha - 0.05) < 1e-9, last = D.holdout[D.holdout.length - 1].res;
  function small(name, value, note, color) { return '<div class="card kpi"><div class="label"><span class="pip" style="--c:' + color + '"></span>' + name + '</div><div class="row"><div class="value">' + value + "</div>" + note + "</div></div>"; }
  var h = '<div class="grid g-side stretch"><section class="card"><div class="card-head">' + chip("trending-up", "Added up over 2026") + '<div class="key end"><span><i class="k"></i>Expected</span><span><i class="k soft"></i>Claimed</span>' + (real ? '<span><i class="k dotr"></i>Holdout, quarter average</span>' : "") + "</div></div>" + chart(yearChart(p, real ? D.holdout : null)) + '</section><div class="stack tiles">' +
    '<section class="card hero"><div class="label muted"><abbr title="Each lift pulled toward what tests here usually do, because winners are partly lucky">Expected lift</abbr></div><div class="value" style="font-size:38px;margin:6px 0">' + pct(p.expected) + '</div><p class="muted num">' + pct2(p.expected_ci) + "</p></section>" +
    small("Claimed", pct(p.claimed), "", "#a39bbd") +
    small('<abbr title="Everyone else against the 5% who never got the changes, last quarter">Holdout</abbr>', real ? pct(last.rel) : "\u2013", badge(real ? pct2(last.rel_ci) : "measured at 0.05 only"), "var(--good)") +
    small("Shipped", p.shipped, badge(p.likely_duds.toFixed(1) + " likely no better", p.likely_duds >= 1 ? "warn" : ""), "var(--a1)") + "</div></div>";
  var dom = domain(p.tests.map(function (t) { return [t.rel - 1.96 * t.se, t.rel + 1.96 * t.se]; }), -0.05, 0.05);
  h += '<section class="card flush"><div class="card-head">' + chip("flask-conical", "Tests") + '<div class="key end"><span><i class="k dotk"></i>Measured</span><span><i class="k ringk"></i>Expected</span></div></div><table class="t"><thead><tr><th>Test</th><th><span class="vh">95% interval</span></th><th class="r">Measured</th><th class="r">Expected</th><th>Shipped</th></tr></thead><tbody>' + p.tests.slice().sort(function (a, b) { return b.shipped - a.shipped || b.rel - a.rel; }).map(function (t) {
    var ci = [t.rel - 1.96 * t.se, t.rel + 1.96 * t.se];
    return plotRow(esc(t.name), t.id + ", " + esc(t.area) + ", " + dshort(t.ended), { dom: dom, lo: ci[0], hi: ci[1], v: t.rel, ring: t.expected, tone: t.shipped ? "ship" : "soft", tip: "measured " + pct(t.rel) + " (" + pct2(ci) + ")\nexpected " + pct(t.expected) }, '<td class="r" data-h="Measured">' + pct(t.rel) + '</td><td class="r" data-h="Expected"><b>' + pct(t.expected) + '</b></td><td class="push">' + (t.shipped ? badge("Shipped", "good", "check") : badge("Not shipped")) + "</td>");
  }).join("") + '</tbody><tfoot><tr><td></td><td class="plot">' + chart(axis(dom, function (v) { return pct(v, 0); })) + "</td><td></td><td></td><td></td></tr></tfoot></table></section>";
  return h;
}
