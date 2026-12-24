/* The year: what the shipped lifts claim, what to expect of them, and what the holdout shows. */
function viewPortfolio() {
  return '<div class="bar"><h1>Portfolio</h1><label for="alpha">Ship when p is under</label><input id="alpha" type="range" min="1" max="20" value="' + Math.round(S.alpha * 100) + '" data-in="alpha"><output id="alphav" class="num">' + S.alpha.toFixed(2) + '</output></div><div id="year">' + yearHTML() + "</div>";
}
function yearHTML() {
  var p = E.program(D.archive, S.alpha), real = Math.abs(S.alpha - 0.05) < 1e-9, last = D.holdout[D.holdout.length - 1].res;
  var h = '<dl class="figs wide"><div><dt>Claimed</dt><dd class="s">' + pct(p.claimed) + '</dd></div><div><dt><abbr title="Each lift pulled toward what tests here usually do, because winners are partly lucky">Expected</abbr></dt><dd>' + pct(p.expected) + '</dd><span class="sub">' + pct2(p.expected_ci) + "</span></div>" +
    '<div><dt><abbr title="Everyone else against the 5% who never got the changes, last quarter">Holdout</abbr></dt><dd class="s">' + (real ? pct(last.rel) : "\u2013") + '</dd><span class="sub">' + (real ? pct2(last.rel_ci) : "only measured for p under 0.05") + '</span></div><div><dt>Shipped</dt><dd class="s">' + p.shipped + " of " + p.tests.length + '</dd><span class="sub">' + p.likely_duds.toFixed(1) + " likely no better</span></div></dl>";
  h += "<section><h2>Added up over 2026</h2>" + chart(yearChart(p, real ? D.holdout : null)) + '<p class="key"><i class="k ln soft"></i>Claimed <i class="k ln"></i>Expected' + (real ? ' <i class="k dotr"></i>Holdout, quarter average' : "") + "</p></section>";
  var dom = domain(p.tests.map(function (t) { return [t.rel - 1.96 * t.se, t.rel + 1.96 * t.se]; }), -0.05, 0.05);
  h += '<section><h2>Tests</h2><table class="t plots"><thead><tr><th>Test</th><th class="plot"></th><th class="r">Measured</th><th class="r">Expected</th><th>Shipped</th></tr></thead><tbody>' + p.tests.slice().sort(function (a, b) { return b.shipped - a.shipped || b.rel - a.rel; }).map(function (t) {
    var ci = [t.rel - 1.96 * t.se, t.rel + 1.96 * t.se];
    return plotRow(esc(t.name), t.id + ", " + esc(t.area) + ", " + dshort(t.ended), { dom: dom, lo: ci[0], hi: ci[1], v: t.rel, ring: t.expected, tone: t.shipped ? "ship" : "soft", tip: "measured " + pct(t.rel) + " (" + pct2(ci) + ")\nexpected " + pct(t.expected) }, '<td class="r" data-h="Measured">' + pct(t.rel) + '</td><td class="r" data-h="Expected"><b>' + pct(t.expected) + '</b></td><td data-h="Shipped">' + (t.shipped ? "Yes" : "No") + "</td>");
  }).join("") + "</tbody><tfoot><tr><td></td><td>" + chart(axis(dom, function (v) { return pct(v, 0); })) + '</td><td></td><td></td><td></td></tr></tfoot></table><p class="key"><i class="k dotk"></i>Measured <i class="k ringk"></i>Expected</p></section>';
  return h;
}
