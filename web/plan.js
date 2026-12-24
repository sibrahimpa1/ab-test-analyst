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
  var p = S.plan, r = planned();
  if (p.base * (1 + p.mde / 100) >= 100) return "<h2>That lift would take conversion past 100%</h2>";
  var cell = function (name, v) { return '<div><div class="muted small">' + name + '</div><div class="value" style="font-size:20px">' + v + "</div></div>"; };
  return '<div class="muted">Users per variant</div><div class="value" style="font-size:40px">' + int(r.most) + '</div><div class="btns" style="gap:12px 32px;margin-top:12px">' + cell("Runs", r.days + " days") + (p.looks > 1 ? cell('<abbr title="Average length when the lift is real, stopping at the first look past its boundary">Typical</abbr>', Math.min(r.days, r.usualDays) + " days") : "") + (r.days > 56 ? badge("Over eight weeks", "", "triangle-alert") : "") + "</div>";
}
function planMore() {
  var p = S.plan, r = planned(), h = ""; if (p.base * (1 + p.mde / 100) >= 100) return "";
  h += '<section class="card"><div class="card-head">' + chip("chart-line", "Chance to see a " + p.mde + "% lift") + "</div>" + chart(powerChart({ n: r.most, power: function (m) { return m ? P.powerAt(p.base / 100, p.mde / 100, m / r.cut / r.d.inflation, r.a) : 0; } })) + "</section>";
  if (p.looks > 1) h += '<section class="card flush"><div class="card-head">' + chip("eye", "Looks") + '</div><table class="t"><thead><tr><th>Look</th><th class="r">Users per variant</th><th class="r">Stop if z is past</th><th class="r">p under</th><th><abbr title="If the lift is real">Stopped by then</abbr></th></tr></thead><tbody>' + r.d.times.map(function (t, i) {
    var by = Math.round(r.d.stop_by[i] * 100);
    return '<tr><td><span class="step">' + (i + 1) + '</span></td><td class="r" data-h="Users">' + int(r.most * t) + '</td><td class="r" data-h="z past">' + r.d.bounds[i].toFixed(2) + '</td><td class="r" data-h="p under">' + (2 * (1 - P.phi(r.d.bounds[i]))).toPrecision(2).replace(/^(\d(?:\.\d+)?)e-(\d+)$/, function (_, m, e) { return (+(m + "e-" + e)).toFixed(+e + 1); }) + '</td><td data-h="Stopped"><div class="lr" style="display:flex;gap:10px;align-items:center"><div style="width:90px">' + meter(by / 100) + '</div><span class="num">' + by + "%</span></div></td></tr>";
  }).join("") + "</tbody></table></section>";
  return h;
}
function viewPlanner() {
  var p = S.plan;
  function range(k, name, lo, hi, step, unit) { return '<div class="f"><div class="lr"><label for="p-' + k + '">' + name + '</label><output id="o-' + k + '">' + p[k] + unit + '</output></div><input id="p-' + k + '" type="range" data-plan="' + k + '" data-unit="' + unit + '" min="' + lo + '" max="' + hi + '" step="' + step + '" value="' + p[k] + '"></div>'; }
  function pick(k, name, xs, full) { return '<div class="f' + (full ? " full" : "") + '"><label for="p-' + k + '">' + name + '</label><select id="p-' + k + '" class="field" data-plan="' + k + '">' + xs.map(function (x) { var v = Array.isArray(x) ? x[0] : x; return '<option value="' + esc(v) + '"' + (String(v) === String(p[k]) ? " selected" : "") + ">" + esc(Array.isArray(x) ? x[1] : x) + "</option>"; }).join("") + "</select></div>"; }
  return pageHead("Planner") + '<div class="grid plan"><form id="plan" class="card fields" data-form="plan">' +
    pick("surface", "Surface", Object.keys(D.plan.traffic).map(function (s) { return [s, s + ", " + int(D.plan.traffic[s]) + " a day"]; }), true) + range("share", "Visitors in the test", 10, 100, 10, "%") + range("base", "Conversion now", 0.5, 20, 0.1, "%") + range("mde", "Smallest lift worth finding", 1, 40, 1, "%") +
    range("arms", "Variants with control", 2, 5, 1, "") + range("looks", "Planned looks", 1, 6, 1, "") + '<div class="fields two">' + pick("alpha", "Significance", [0.01, 0.05, 0.1]) + pick("power", "Power", [[0.8, "80%"], [0.9, "90%"]]) + "</div>" +
    '<label class="chk"><input type="checkbox" data-plan="cuped"' + (p.cuped ? " checked" : "") + '> <span>Use earlier visits <abbr title="CUPED: the average variance it removed in past tests here">\u2212' + Math.round(noise() * 100) + "% variance</abbr></span></label></form>" +
    '<div class="stack"><section class="card hero plan-top"><div id="planout">' + planHTML() + "</div>" +
    (can("plan.edit") ? '<div class="f plan-add"><label for="p-name">Test name</label><input id="p-name" class="field" form="plan" name="name" maxlength="120" required minlength="3" value="' + esc(p.name) + '" data-plan="name" autocomplete="off"><button class="btn" form="plan">' + ico("calendar-days") + "Add to calendar</button></div>" : "") + '</section><div id="planmore" class="stack">' + planMore() + "</div></div></div>";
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
