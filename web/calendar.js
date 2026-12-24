/* The calendar: planned tests on the surfaces whose visitors they share. Bars move by drag or arrow
   keys, in a draft with undo; saving replaces the plan only if nobody else saved first. */
var C = { draft: null, past: [], next: [], sel: null, version: 0 }; // version: the saved plan the draft started from
function calReset() { if (D) { C.draft = D.plan.tests.filter(function (t) { return t.status === "planned"; }); C.past = []; C.next = []; C.version = D.plan.version; } }
function calFixed() { return D.plan.tests.filter(function (t) { return t.status !== "planned"; }); }
function calAll() { return calFixed().concat(C.draft); }
function calDirty() { return JSON.stringify(C.draft) !== JSON.stringify(D.plan.tests.filter(function (t) { return t.status === "planned"; })); }
function calSet(tests, text) { C.past.push(C.draft); C.next = []; C.draft = tests; if (text) toast(text, "cal-undo"); }
function calChange(id, change, text) { calSet(C.draft.map(function (t) { return t.id === id ? Object.assign({}, t, change) : t; }), text); }
function calIssues() { return E.conflicts(calAll(), D.plan.traffic, D.plan.freezes, D.today, D.plan.wary); }
function calSpot(t, from) {
  var busy = calAll().filter(function (u) { return u.surface === t.surface && u.id !== t.id; }).map(function (u) { var a = E.day(u.start); return [u.share, a, a + E.length(u, D.plan.traffic)]; });
  return E.iso(E.earliest(t, busy, D.plan.traffic, D.plan.freezes, Math.max(E.day(D.today) + 1, from)));
}
function calFix(i) {
  var c = calIssues()[i], ours = c.ids.map(function (id) { return C.draft.find(function (t) { return t.id === id; }); }).filter(function (t) { return t && !t.pinned; });
  if (!ours.length) return toast("Those tests are pinned or running.");
  var t = ours.sort(function (a, b) { return a.value - b.value || (a.start < b.start ? 1 : -1); })[0], to = calSpot(t, E.day(t.start));
  calChange(t.id, { start: to }, t.id + " moved to " + dshort(to));
}
function issueText(c) {
  if (c.kind === "traffic") return [c.surface + " at " + c.share + "%", c.ids.join(", ") + ", " + dnum(c.from) + " to " + dnum(c.to)];
  if (c.kind === "freeze") return [c.ids[0] + " " + c.what + " in the " + c.name.toLowerCase(), dnum(c.from)];
  if (c.kind === "past") return [c.ids[0] + " starts in the past", dnum(c.from)];
  if (c.kind === "long") return [c.ids[0] + " runs " + c.days + " days", "Over eight weeks: raise the share or the smallest lift"];
  return [c.ids.join(" and "), dnum(c.from) + " to " + dnum(c.to)];
}
function gantt(w) {
  var tr = D.plan.traffic, tests = calAll(), at = E.spans(tests, tr), today = E.day(D.today), edit = can("plan.edit");
  var from = today - 14, to = Math.max(today + 126, Math.max.apply(null, tests.map(function (t) { return at[t.id][1]; })) + 7);
  var side = w < 640 ? 96 : 140, ppd = Math.max(6, (w - side) / (to - from)), W = side + ppd * (to - from), LH = 38;
  var X = function (d) { return side + (d - from) * ppd; }, bad = {}, h = "";
  calIssues().forEach(function (c) { if (c.kind !== "wary") c.ids.forEach(function (i) { bad[i] = 1; }); });
  var weeks = "", mon = from + ((8 - new Date(from * 864e5).getUTCDay()) % 7);
  for (var d = mon, k = 0; d < to; d += 7, k++) weeks += '<i class="wk" style="left:' + n1(X(d)) + 'px"></i>' + (k % (ppd < 8 ? 2 : 1) === 0 ? '<span class="wl" style="left:' + n1(X(d)) + 'px">' + dnum(d) + "</span>" : "");
  D.plan.freezes.forEach(function (f) { weeks += '<i class="frz" style="left:' + n1(X(E.day(f.from))) + "px;width:" + n1((E.day(f.to) - E.day(f.from) + 1) * ppd) + 'px" title="' + esc(f.name) + '"></i>'; });
  weeks += '<i class="now" style="left:' + n1(X(today)) + 'px" title="Today"></i>';
  Object.keys(tr).forEach(function (s) {
    var here = tests.filter(function (t) { return t.surface === s; }).sort(function (a, b) { return at[a.id][0] - at[b.id][0]; }), lanes = [], bars = "";
    here.forEach(function (t) {
      var a = at[t.id], l = lanes.findIndex(function (e) { return e <= a[0]; }); if (l < 0) l = lanes.length; lanes[l] = a[1];
      var move = edit && t.status === "planned" && !t.pinned, left = Math.max(X(a[0]), side), width = Math.max(18, X(a[1]) - left - 2);
      bars += '<button class="tb' + (t.status !== "planned" ? " run" : "") + (bad[t.id] ? " bad" : "") + (C.sel === t.id ? " sel" : "") + (move ? " mv" : "") + '" data-act="cal-pick" data-id="' + t.id + '" data-ppd="' + ppd + '" style="left:' + n1(left) + "px;width:" + n1(width) + "px;top:" + (4 + l * LH) + 'px" aria-label="' +
        esc(t.id + " " + t.name + ", " + dshort(t.start) + " to " + dnum(a[1] - 1) + ", " + t.share + "% of visitors" + (bad[t.id] ? ", has a conflict" : "") + (move ? ". Arrow keys move it" : "")) + '"><b>' + t.id + "</b> " + esc(t.name) + (t.share < 100 ? ", " + t.share + "%" : "") + "</button>";
    });
    h += '<div class="lane" style="height:' + (Math.max(1, lanes.length) * LH + 8) + 'px"><span class="sf" style="width:' + side + 'px">' + esc(s) + "</span>" + bars + "</div>";
  });
  return '<div class="gantt" style="width:' + n1(W) + 'px"><div class="weeks">' + weeks + '</div><div class="lanes">' + h + "</div></div>";
}
function calForm() {
  var t = C.draft.find(function (x) { return x.id === C.sel; }), run = !t && calFixed().find(function (x) { return x.id === C.sel; });
  if (run) return '<div class="card-head">' + chip("activity", run.id) + "</div><h2>" + esc(run.name) + '</h2><p class="muted" style="margin:4px 0 16px">Running since ' + dshort(run.start) + '</p><a class="btn" href="#exp/' + run.id + '">Open test' + ico("arrow-right") + "</a>";
  if (!t) return empty("calendar-days", "Select a test to edit it");
  var edit = can("plan.edit"), off = edit ? "" : " disabled", days = E.length(t, D.plan.traffic);
  function f(k, name, input, full) { return '<div class="f' + (full ? " full" : "") + '"><label for="c-' + k + '">' + name + "</label>" + input + "</div>"; }
  function num(k, v, lo, hi, step) { return '<input id="c-' + k + '" class="field" type="number" data-cal="' + k + '" value="' + v + '" min="' + lo + '" max="' + hi + '" step="' + step + '"' + off + ">"; }
  return '<div class="card-head">' + chip("pen-line", t.id) + '<span class="muted small end">' + days + " days, ends " + dnum(E.day(t.start) + days - 1) + '</span></div><div class="fields two">' + f("name", "Name", '<input id="c-name" class="field" data-cal="name" maxlength="120" value="' + esc(t.name) + '"' + off + ">", true) +
    f("surface", "Surface", '<select id="c-surface" class="field" data-cal="surface"' + off + ">" + Object.keys(D.plan.traffic).map(function (s) { return "<option" + (s === t.surface ? " selected" : "") + ">" + esc(s) + "</option>"; }).join("") + "</select>") +
    f("start", "Start", '<input id="c-start" class="field" type="date" data-cal="start" value="' + t.start + '"' + off + ">") + f("share", "Visitors, %", num("share", t.share, 10, 100, 10)) +
    f("mde", "Smallest lift, %", num("mde", Math.round(t.mde * 1000) / 10, 1, 100, 1)) + f("arms", "Variants", num("arms", t.arms, 2, 5, 1)) + f("value", "Value, 1 to 5", num("value", t.value, 1, 5, 1)) + "</div>" +
    (edit ? '<div class="btns" style="margin-top:18px;justify-content:space-between"><label class="chk"><input type="checkbox" data-cal="pinned"' + (t.pinned ? " checked" : "") + '> Keep in place</label><button class="btn sm" data-act="cal-del">' + ico("trash-2") + "Remove</button></div>" : "");
}
var KIND = { traffic: ["users", "bad"], freeze: ["snowflake", "bad"], past: ["clock", "bad"], long: ["hourglass", "bad"], wary: ["git-branch", "warn"] };
function viewCalendar() {
  var is = calIssues(), hard = is.filter(function (c) { return c.kind !== "wary"; }), edit = can("plan.edit"), dirty = calDirty();
  var h = pageHead("Calendar", plural(C.draft.length, "test") + " planned, " + (hard.length ? '<span class="t-bad">' + plural(hard.length, "conflict") + "</span>" : "no conflicts"), edit ? '<div class="btns"><button class="btn" data-act="cal-undo" aria-label="Undo"' + (C.past.length ? "" : " disabled") + ">" + ico("undo-2") + '</button><button class="btn" data-act="cal-redo" aria-label="Redo"' + (C.next.length ? "" : " disabled") + ">" + ico("redo-2") + '</button><button class="btn" data-act="cal-auto">' + ico("wand-sparkles") + 'Plan for me</button><button class="btn primary" data-act="cal-save"' + (dirty ? "" : " disabled") + ">" + ico("save") + "Save</button></div>" : badge("View only", "line", "eye"));
  h += '<section class="card flush"><div class="card-head">' + chip("calendar-days", "Schedule") + '<div class="key end"><span><i class="k" style="height:10px;border-radius:4px"></i>Running</span><span><i class="k" style="height:10px;border-radius:4px;background:#d9c8fa"></i>Planned</span><span><i class="k" style="height:10px;border-radius:4px;background:#f5a9ba"></i>Conflict</span><span><i class="k" style="height:10px;border-radius:4px;background:#c5d8ee"></i>Freeze</span></div></div><div class="gwrap" tabindex="0" role="region" aria-label="Test calendar">' + chart(gantt) + "</div></section>";
  function row(c, i) {
    var x = issueText(c), k = KIND[c.kind], canFix = edit && (c.kind === "traffic" || c.kind === "freeze" || c.kind === "past");
    return "<li>" + tile(k[0], k[1]) + '<div class="grow"><b>' + esc(x[0]) + '</b><span class="sub">' + esc(x[1]) + "</span></div>" + (canFix ? '<button class="btn sm" data-act="cal-fix" data-i="' + i + '" aria-label="Fix: ' + esc(x[0]) + '">Fix</button>' : "") + "</li>";
  }
  var list = is.map(function (c, i) { return [c, i]; }).sort(function (a, b) { return a[0].from - b[0].from; }), near = is.length - hard.length;
  function rows(wary) { return '<ul class="list">' + list.filter(function (p) { return (p[0].kind === "wary") === wary; }).map(function (p) { return row(p[0], p[1]); }).join("") + "</ul>"; }
  h += '<div class="cal"><div class="stack"><section class="card flush"><div class="card-head">' + chip("flag", "Conflicts") + '<span class="muted small">' + (hard.length || "") + "</span></div>" + (hard.length ? rows(false) : empty("check", "No conflicts")) + "</section>" +
    (near ? '<section class="card flush"><div class="card-head">' + chip("git-branch", "May affect each other") + '<span class="muted small">as <a href="#exp/E-101/overlaps">E-101 and E-105</a> did</span></div>' + rows(true) + "</section>" : "") + '</div><section id="calform" class="card">' + calForm() + "</section></div>";
  return h;
}
function calEdit(k, el) {
  var t = C.draft.find(function (x) { return x.id === C.sel; }), v = el.type === "checkbox" ? el.checked : el.value; if (!t) return;
  if (!el.checkValidity() || v === "") { toast("That value isn\u2019t allowed here."); return render(); }
  var ch = {};
  if (k === "mde") ch.mde = +v / 100; else if (k === "share" || k === "arms" || k === "value") ch[k] = +v; else ch[k] = v;
  if (k === "name" && v.trim().length < 3) { toast("A test needs a name."); return render(); }
  if (k === "mde" || k === "share" || k === "arms" || k === "surface") ch.days = undefined;
  calChange(t.id, ch); render("#c-" + k);
}
function calShift(id, days) {
  var t = C.draft.find(function (x) { return x.id === id; }); if (!t || t.pinned || !days || !can("plan.edit")) return;
  var to = Math.max(E.day(D.today) + 1, E.day(t.start) + days); C.sel = id;
  calChange(id, { start: E.iso(to) }); render('.tb[data-id="' + id + '"]');
}
