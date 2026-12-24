/* Charts. Each is a function of its width, drawn into a placeholder after the view is in the page, so
   type stays the same size on a phone. Hover text sits on wide invisible targets. */
var DRAW = {}, drawn = 0;
function chart(fn, cls) { var k = "c" + (++drawn); DRAW[k] = fn; return '<div class="ch ' + (cls || "") + '" data-c="' + k + '"></div>'; }
function mount() { document.querySelectorAll("[data-c]").forEach(function (el) { var f = DRAW[el.dataset.c]; if (f) el.innerHTML = f(Math.max(120, el.clientWidth || 700)); }); }

function lin(a, b, x, y) { return function (v) { return x + (Math.min(Math.max(v, Math.min(a, b)), Math.max(a, b)) - a) / (b - a || 1) * (y - x); }; }
function n1(x) { return Math.round(x * 10) / 10; }
function svg(w, h, label, body) { return '<svg width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="' + esc(label) + '">' + body + "</svg>"; }
function rule(x1, y1, x2, y2, cls) { return '<line x1="' + n1(x1) + '" y1="' + n1(y1) + '" x2="' + n1(x2) + '" y2="' + n1(y2) + '" class="' + cls + '"/>'; }
function label(x, y, t, a, cls) { return '<text x="' + n1(x) + '" y="' + n1(y) + '" text-anchor="' + (a || "start") + '" class="' + (cls || "") + '">' + esc(t) + "</text>"; }
function path(pts, cls) { return '<polyline points="' + pts.map(function (p) { return n1(p[0]) + "," + n1(p[1]); }).join(" ") + '" class="' + cls + '"/>'; }
function hit(x, y, w, h, tip) { return '<rect x="' + n1(x) + '" y="' + n1(y) + '" width="' + n1(w) + '" height="' + n1(h) + '" class="hit" data-tip="' + esc(tip) + '"/>'; }
function steps(lo, hi, n) {
  var raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), k = [1, 2, 2.5, 5, 10].find(function (m) { return m * mag >= raw; }) * mag, out = [];
  for (var v = Math.ceil(lo / k) * k; v <= hi + 1e-12; v += k) out.push(Math.abs(v) < k / 1e6 ? 0 : v);
  return out;
}
function dayTicks(n, w) { var k = Math.max(1, Math.ceil(n / Math.max(3, Math.floor(w / 70)))), out = []; for (var i = 0; i < n; i += k) out.push(i); return out; }

/* hover target, with a guide line and a dot that show while the pointer is on it */
function probe(x, w, top, bottom, text, y) {
  return hit(x - w / 2, top, w, bottom - top, text) + '<g class="pt">' + rule(x, top, x, bottom, "") + (y == null ? "" : '<circle cx="' + n1(x) + '" cy="' + n1(y) + '" r="5" class="dot t-ink"/>') + "</g>";
}
function under(pts, base, cls) { return '<polygon class="' + cls + '" points="' + [[pts[0][0], base]].concat(pts, [[pts[pts.length - 1][0], base]]).map(function (p) { return n1(p[0]) + "," + n1(p[1]); }).join(" ") + '"/>'; }

/* the gauge: no effect is straight up, losses lean left, wins lean right; the arc is the interval */
var SPAN = 0.3;
function gauge(o) {
  return function (w) {
    var R = Math.min(w / 2 - 16, 104), cx = w / 2, cy = R + 14, H = cy + 26;
    var at = function (v) { var a = Math.PI * (1 - (Math.max(-SPAN, Math.min(SPAN, v)) + SPAN) / (2 * SPAN)); return [cx + R * Math.cos(a), cy - R * Math.sin(a)]; };
    var arc = function (a, b, cls) { var p = at(a), q = at(b); return '<path class="arc ' + cls + '" d="M' + n1(p[0]) + " " + n1(p[1]) + "A" + n1(R) + " " + n1(R) + " 0 0 1 " + n1(q[0]) + " " + n1(q[1]) + '"/>'; };
    var g = arc(-SPAN, -0.024, "lo") + arc(0.024, SPAN, "hi") + label(cx - R, cy + 22, "\u2212" + SPAN * 100 + "%", "middle") + label(cx + R, cy + 22, "+" + SPAN * 100 + "%", "middle") + label(cx, cy - R + 26, "0", "middle");
    var p = at(o.v);
    g += arc(o.lo, o.hi, "t-" + o.tone) + '<circle class="knob t-' + o.tone + '" cx="' + n1(p[0]) + '" cy="' + n1(p[1]) + '" r="9"/>';
    g += label(cx, cy - 14, pct(o.v), "middle", "big") + label(cx, cy + 5, pct(o.lo) + " to " + pct(o.hi), "middle");
    return svg(w, H, "Lift " + pct(o.v) + ", 95% interval " + pct(o.lo) + " to " + pct(o.hi), g);
  };
}
function toneOf(v) { return { ship: "ship", dont_ship: "dont", invalid: "dont", keep_running: "warn", running: "run" }[v] || "soft"; }

/* one interval on a shared scale: the row plot used in every results table */
function bar(o) {
  return function (w) {
    var X = lin(o.dom[0], o.dom[1], 8, w - 8), h = 28, y = 14, s = rule(X(0), 0, X(0), h, "zero");
    s += rule(X(o.lo), y, X(o.hi), y, "iv t-" + o.tone) + '<circle cx="' + n1(X(o.v)) + '" cy="' + y + '" r="6" class="dot t-' + o.tone + '"/>';
    if (o.ring != null) s += '<circle cx="' + n1(X(o.ring)) + '" cy="' + y + '" r="4.5" class="ring"/>';
    return svg(w, h, o.tip, s + hit(0, 0, w, h, o.tip));
  };
}
function axis(dom, fmt) { return function (w) { var X = lin(dom[0], dom[1], 8, w - 8); return svg(w, 18, "Scale", steps(dom[0], dom[1], Math.max(2, Math.min(5, w / 70))).map(function (v) { return label(Math.min(w - 14, Math.max(14, X(v))), 13, fmt(v), "middle"); }).join("")); }; }
function domain(rows, lo, hi) { rows.forEach(function (r) { lo = Math.min(lo, r[0]); hi = Math.max(hi, r[1]); }); return [Math.max(lo, -0.8), Math.min(hi, 0.8)]; }

function liftChart(it) {
  return function (w) {
    var s = it.a.series, n = s.length, H = w < 500 ? 230 : 290, L = 44, R = 10, T = 14, B = 26, stop = S.stop[it.e.id] || n;
    var late = s.slice(Math.min(2, n - 1)), lo = Math.min.apply(null, late.map(function (x) { return x.lo; }).concat(-0.05)), hi = Math.max.apply(null, late.map(function (x) { return x.hi; }).concat(0.05));
    var X = lin(1, Math.max(2, n), L, w - R), Y = lin(lo, hi, H - B, T), g = "";
    steps(lo, hi, 5).forEach(function (v) { g += rule(L, Y(v), w - R, Y(v), v === 0 ? "zero" : "gridl") + label(L - 8, Y(v) + 4, pct(v, 0), "end"); });
    g += '<polygon class="band" points="' + s.map(function (x) { return n1(X(x.day)) + "," + n1(Y(x.hi)); }).concat(s.slice().reverse().map(function (x) { return n1(X(x.day)) + "," + n1(Y(x.lo)); })).join(" ") + '"/>';
    ((it.a.looks || {}).done || []).forEach(function (k) {
      g += rule(X(k.day), T, X(k.day), H - B, "look") + label(X(k.day) + (k.day > n * 0.85 ? -5 : 5), T + 9, "Look " + k.look + (k.crossed ? ", crossed" : ""), k.day > n * 0.85 ? "end" : "start", "ink");
    });
    g += path(s.map(function (x) { return [X(x.day), Y(x.rel)]; }), "line");
    s.forEach(function (x) { if (x.p < D.settings.alpha) g += '<circle cx="' + n1(X(x.day)) + '" cy="' + n1(Y(x.rel)) + '" r="4" class="dot t-warn"/>'; });
    dayTicks(n, w).forEach(function (i) { g += label(X(i + 1), H - 8, dshort(s[i].date), !i ? "start" : i === n - 1 ? "end" : "middle"); });
    g += rule(X(stop), T, X(stop), H - B, "cursor") + '<circle cx="' + n1(X(stop)) + '" cy="' + n1(Y(s[stop - 1].rel)) + '" r="7" class="dot t-ink"/>';
    var each = (w - L - R) / Math.max(1, n - 1);
    s.forEach(function (x) { g += probe(X(x.day), each, T, H - B, dshort(x.date) + ", day " + x.day + "\n" + pct(x.rel) + " (" + pct(x.lo) + " to " + pct(x.hi) + ")\np " + pv(x.p) + ", always valid " + pv(x.seq_p), Y(x.rel)); });
    return svg(w, H, "Lift by day with its 95% interval", g);
  };
}

/* one or two lines by day on a linear or log scale, with a limit */
function dayLine(o) {
  return function (w) {
    var n = o.days.length, H = 180, L = 44, R = 8, T = 12, B = 24, f = o.log ? function (v) { return Math.log10(Math.max(v, o.y[0])); } : function (v) { return v; };
    var X = lin(0, Math.max(1, n - 1), L, w - R), y0 = lin(f(o.y[0]), f(o.y[1]), H - B, T), Y = function (v) { return y0(f(v)); }, g = "";
    o.ticks.forEach(function (t) { g += rule(L, Y(t), w - R, Y(t), "gridl") + label(L - 8, Y(t) + 4, o.fmt(t), "end"); });
    if (o.limit != null) g += rule(L, Y(o.limit), w - R, Y(o.limit), "limit") + label(w - R, Y(o.limit) + (o.under ? 14 : -5), o.limitText, "end", "t-bad");
    (o.marks || []).forEach(function (m) { g += rule(X(m[0]), T, X(m[0]), H - B, "look") + label(X(m[0]) + (m[0] > n / 2 ? -5 : 5), o.markY || T + 9, m[1], m[0] > n / 2 ? "end" : "start", "ink"); });
    g += under(o.lines[0].map(function (v, i) { return [X(i), Y(v)]; }), H - B, "area");
    o.lines.forEach(function (l, k) { g += path(l.map(function (v, i) { return [X(i), Y(v)]; }), k ? "line soft" : "line"); if (n < 2) g += '<circle cx="' + X(0) + '" cy="' + n1(Y(l[0])) + '" r="3" class="dot t-ink"/>'; });
    dayTicks(n, w).forEach(function (i) { g += label(X(i), H - 6, dshort(o.days[i]), !i ? "start" : i === n - 1 ? "end" : "middle"); });
    var each = (w - L - R) / Math.max(1, n - 1);
    o.days.forEach(function (d, i) { g += probe(X(i), each, T, H - B, dshort(d) + "\n" + o.tip(i), Y(o.lines[0][i])); });
    return svg(w, H, o.aria, g);
  };
}

function yearChart(prog, hold, small) {
  return function (w) {
    var H = small ? 268 : w < 500 ? 260 : window.innerWidth > 1100 ? 420 : 320, L = 46, wide = w >= 520, R = wide ? 118 : 12, T = 14, B = 26, t = prog.tests;
    var d0 = E.day("2026-01-01"), d1 = E.day("2026-12-31"), top = Math.max(prog.claimed, prog.expected_ci[1], hold ? Math.max.apply(null, hold.map(function (h) { return h.res.rel_ci[1]; })) : 0) * 1.05 + 0.01;
    var bottom = Math.min(-0.02, hold ? Math.min.apply(null, hold.map(function (h) { return h.res.rel_ci[0]; })) : 0), X = lin(d0, d1, L, w - R), Y = lin(bottom, top, H - B, T), g = "";
    steps(bottom, top, 5).forEach(function (v) { g += rule(L, Y(v), w - R, Y(v), v === 0 ? "zero" : "gridl") + label(L - 8, Y(v) + 4, pct(v, 0), "end"); });
    MONTHS.forEach(function (m, i) { if (i % (w < 700 ? 3 : 1) === 0) g += label(X(E.day("2026-" + ("0" + (i + 1)).slice(-2) + "-01")), H - 8, m); });
    function stair(key) { var pts = [[X(d0), Y(0)]], y = 0; t.forEach(function (x) { var d = X(E.day(x.ended)); pts.push([d, Y(y)]); y = x[key]; pts.push([d, Y(y)]); }); pts.push([w - R, Y(y)]); return pts; }
    g += under(stair("expected_total"), Y(0), "area") + path(stair("claimed_total"), "line soft") + path(stair("expected_total"), "line");
    if (hold) hold.forEach(function (h) {
      var x = X(E.day(h.ends)) - 4;
      g += rule(x, Y(h.res.rel_ci[0]), x, Y(h.res.rel_ci[1]), "iv t-ship") + '<circle cx="' + n1(x) + '" cy="' + n1(Y(h.res.rel)) + '" r="6" class="dot t-ship"/>' + hit(x - 12, T, 24, H - T - B, h.quarter + " holdout\n" + pct(h.res.rel) + " (" + pct(h.res.rel_ci[0]) + " to " + pct(h.res.rel_ci[1]) + ")\n" + int(h.users) + " people held out");
    });
    t.forEach(function (x) { if (x.shipped) { var d = X(E.day(x.ended)); g += probe(d, 18, T, H - B, x.name + "\nmeasured " + pct(x.rel) + ", expected " + pct(x.expected) + "\ntotal " + pct(x.claimed_total) + ", expected " + pct(x.expected_total), Y(x.expected_total)); } });
    if (wide) g += label(w - R + 8, Y(prog.claimed) + 4, "Claimed " + pct(prog.claimed, 0), "start", "ink") + label(w - R + 8, Y(prog.expected) + (Math.abs(Y(prog.expected) - Y(prog.claimed)) < 16 ? 18 : 4), "Expected " + pct(prog.expected, 0), "start", "ink strong");
    return svg(w, H, "Shipped lifts added up over the year", g);
  };
}

function powerChart(o) {
  return function (w) {
    var H = 230, L = 44, R = 10, T = 12, B = 26, X = lin(0, o.n * 1.6, L, w - R), Y = lin(0, 1, H - B, T), g = "", pts = [];
    [0, 0.25, 0.5, 0.75, 1].forEach(function (v) { g += rule(L, Y(v), w - R, Y(v), "gridl") + label(L - 8, Y(v) + 4, v * 100 + "%", "end"); });
    for (var i = 1; i <= 48; i++) { var m = o.n * 1.6 * i / 48; pts.push([X(m), Y(o.power(m))]); g += probe(X(m), (w - L) / 48, T, H - B, int(m) + " per variant\n" + Math.round(o.power(m) * 100) + "% chance to see it", Y(o.power(m))); }
    g = under(pts, H - B, "area") + g + path(pts, "line") + rule(X(o.n), T, X(o.n), H - B, "cursor") + '<circle cx="' + n1(X(o.n)) + '" cy="' + n1(Y(o.power(o.n))) + '" r="7" class="dot t-ink"/>' + label(X(o.n), H - 8, int(o.n), "middle", "ink") + label(L, H - 8, "0");
    return svg(w, H, "Chance to see the lift by users per variant", g);
  };
}
