/* The planner: users and days for a test, with planned looks, and a way into the calendar. */
var NOISE = null; // how much earlier visits have cut the variance in past tests here
function noise() {
  if (NOISE === null) { var r = D.items.map(function (it) { return it.a.primary.cuped; }).filter(Boolean).map(function (c) { return c.reduction; }); NOISE = r.length ? r.reduce(function (a, b) { return a + b; }, 0) / r.length : 0; }
  return NOISE;
}
function planned() {
  var p = S.plan, a = p.alpha / (p.arms - 1), d = E.design(p.looks, a, p.power), cut = p.cuped ? 1 - noise() : 1;
  var n = Math.ceil(P.sampleSize(p.base / 100, p.mde / 100, a, p.power) * cut), most = Math.ceil(n * d.inflation), day = D.plan.traffic[p.surface] * p.share / 100 / p.arms;
  var weeks = Math.max(2, Math.ceil(Math.ceil(most / day) / 7));
  return { d: d, n: n, most: most, usual: Math.ceil(n * d.average), days: weeks * 7, usualDays: Math.ceil(n * d.average / day), a: a, cut: cut };
}
function planHTML() {
  var p = S.plan, r = planned(), over = p.base * (1 + p.mde / 100) >= 100;
  if (over) return '<p class="empty">That lift would take conversion past 100%.</p>';
  var h = '<dl class="figs wide"><div><dt>Users per variant</dt><dd>' + int(r.most) + '</dd></div><div><dt>Runs</dt><dd class="s">' + r.days + " days</dd>" + (r.days > 56 ? '<span class="sub bad">Over eight weeks</span>' : "") + "</div>" +
    (p.looks > 1 ? '<div><dt><abbr title="Average length when the lift is real, stopping at the first look past its boundary">Typical</abbr></dt><dd class="s">' + Math.min(r.days, r.usualDays) + " days</dd></div>" : "") + "</dl>";
  if (p.looks > 1) h += '<section><h2>Looks</h2><table class="t"><thead><tr><th>Look</th><th class="r">Users per variant</th><th class="r">Stop if z is past</th><th class="r">p under</th><th class="r"><abbr title="If the lift is real">Stopped by then</abbr></th></tr></thead><tbody>' + r.d.times.map(function (t, i) {
    return '<tr><td data-h="Look">' + (i + 1) + '</td><td class="r" data-h="Users">' + int(r.most * t) + '</td><td class="r" data-h="z past">' + r.d.bounds[i].toFixed(2) + '</td><td class="r" data-h="p under">' + (2 * (1 - P.phi(r.d.bounds[i]))).toPrecision(2).replace(/^(\d(?:\.\d+)?)e-(\d+)$/, function (_, m, e) { return (+(m + "e-" + e)).toFixed(+e + 1); }) + '</td><td class="r" data-h="Stopped">' + Math.round(r.d.stop_by[i] * 100) + "%</td></tr>";
  }).join("") + "</tbody></table></section>";
  return h + "<section><h2>Chance to see a " + p.mde + "% lift</h2>" + chart(powerChart({ n: r.most, power: function (m) { return m ? P.powerAt(p.base / 100, p.mde / 100, m / r.cut / r.d.inflation, r.a) : 0; } })) + "</section>";
}
function viewPlanner() {
  var p = S.plan;
  function range(k, name, lo, hi, step, unit) { return '<label for="p-' + k + '">' + name + '</label><output id="o-' + k + '" class="num">' + p[k] + unit + '</output><input id="p-' + k + '" type="range" data-plan="' + k + '" data-unit="' + unit + '" min="' + lo + '" max="' + hi + '" step="' + step + '" value="' + p[k] + '">'; }
  function pick(k, name, xs) { return '<label for="p-' + k + '">' + name + '</label><select id="p-' + k + '" data-plan="' + k + '">' + xs.map(function (x) { var v = Array.isArray(x) ? x[0] : x; return '<option value="' + esc(v) + '"' + (String(v) === String(p[k]) ? " selected" : "") + ">" + esc(Array.isArray(x) ? x[1] : x) + "</option>"; }).join("") + "</select>"; }
  return '<h1>Planner</h1><div class="planner"><form class="inputs" data-form="plan">' +
    pick("surface", "Surface", Object.keys(D.plan.traffic).map(function (s) { return [s, s + ", " + int(D.plan.traffic[s]) + " a day"]; })) + range("share", "Visitors in the test", 10, 100, 10, "%") + range("base", "Conversion now", 0.5, 20, 0.1, "%") + range("mde", "Smallest lift worth finding", 1, 40, 1, "%") +
    range("arms", "Variants with control", 2, 5, 1, "") + range("looks", "Planned looks", 1, 6, 1, "") + pick("alpha", "Significance", [0.01, 0.05, 0.1]) + pick("power", "Power", [[0.8, "80%"], [0.9, "90%"]]) +
    '<label class="chk"><input type="checkbox" data-plan="cuped"' + (p.cuped ? " checked" : "") + '> <span>Use earlier visits <abbr title="CUPED: the average variance it removed in past tests here">\u2212' + Math.round(noise() * 100) + "% variance</abbr></span></label>" +
    (can("plan.edit") ? '<label for="p-name">Name</label><input id="p-name" name="name" maxlength="120" required minlength="3" value="' + esc(p.name) + '" data-plan="name" autocomplete="off"><button class="btn">Add to calendar</button>' : "") +
    '</form><div id="planout">' + planHTML() + "</div></div>";
}
function planAdd() {
  var p = S.plan, r = planned(), ids = C.draft.map(function (t) { return +t.id.slice(2); }), id = "P-" + ("0" + (Math.max.apply(null, ids.concat(0)) + 1)).slice(-2);
  if (r.days > 364) return toast("That would run for more than a year. Raise the smallest lift.");
  if (p.name.trim().length < 3) return toast("A test needs a name.");
  var t = { id: id, name: p.name.trim(), surface: p.surface, start: D.today, value: p.value, share: p.share, mde: p.mde / 100, arms: p.arms, baseline: p.base / 100, status: "planned", days: r.days };
  t.start = calSpot(t, 0);
  calSet(C.draft.concat(t)); C.sel = id; p.name = ""; location.hash = "#calendar";
  toast(id + " starts " + dshort(t.start) + ", the first free slot", "cal-undo");
}
