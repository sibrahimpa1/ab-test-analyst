/* Routes and events. */
var NAV = [["registry", "Overview", "layout-dashboard"], ["tests", "Tests", "flask-conical"], ["calendar", "Calendar", "calendar-days"], ["portfolio", "Portfolio", "trending-up"], ["planner", "Planner", "sliders-horizontal"], ["admin", "Admin", "settings"]];
var VIEWS = { registry: viewDesk, tests: viewTests, exp: viewExp, calendar: viewCalendar, portfolio: viewPortfolio, planner: viewPlanner, read: viewRead, admin: viewAdmin };
function chrome() {
  var now = S.view === "exp" || S.view === "read" ? "tests" : S.view, title = S.view === "read" ? "Read a test" : S.view === "exp" && item(S.id) ? item(S.id).e.name : (NAV.find(function (n) { return n[0] === now; }) || NAV[0])[1], n = waiting().length;
  document.title = title + " \u00b7 Lift";
  $("#nav").innerHTML = NAV.map(function (x) { return '<a href="#' + x[0] + '"' + (x[0] === now ? ' aria-current="page"' : "") + '><span class="ico">' + ico(x[2]) + "</span>" + x[1] + (x[0] === "tests" && n ? '<span class="count">' + n + '<span class="vh"> waiting for you</span></span>' : "") + "</a>"; }).join("");
  var u = D.users[S.user] || { name: S.user, role: "" }, choose = !D.live || auth.mode === "demo";
  $("#who").innerHTML = '<span class="avatar">' + esc(initials(u.name)) + '</span><span class="me"><b>' + esc(u.name) + '</b><span class="role">' + esc(u.role) + "</span></span>" + (choose ? ico("chevron-down") + '<label class="vh" for="user">Person</label><select id="user" data-in="user">' + Object.keys(D.users).map(function (k) { return '<option value="' + k + '"' + (k === S.user ? " selected" : "") + ">" + esc(D.users[k].name + ", " + D.users[k].role) + "</option>"; }).join("") + "</select>"
    : auth.mode === "token" ? '<button class="link small" data-act="signout">Sign out</button>' : "");
  $("#folio").innerHTML = esc(dshort(D.today) + " " + D.today.slice(0, 4)) + (D.live && auth.mode !== "demo" ? "" : ', <a href="https://github.com/sibrahimpa1/ab-test-analyst">demo data</a>');
}
function route() {
  var p = (location.hash.slice(1) || "registry").split("?")[0].split("/"), v = p[0];
  S.sub = p[1] || "";
  if (v === "rules" || v === "evals") { S.view = "admin"; S.sub = v; }
  else if (v === "exp") { S.view = "exp"; S.id = p[1]; S.sub = p[2] || ""; }
  else S.view = own(VIEWS, v) ? v : "registry"; // #monitor is now part of the desk
}
function render(focus) {
  if (!D) return;
  route(); chrome();
  var a = document.activeElement, back = focus || (a && a.id && a.id !== "view" ? "#" + a.id : null), g = $(".gwrap"), left = g ? g.scrollLeft : null;
  DRAW = {};
  $("#view").innerHTML = VIEWS[S.view]();
  mount();
  if (left && $(".gwrap")) $(".gwrap").scrollLeft = left;
  if (back) { var el = $(back); if (el) el.focus({ preventScroll: true }); }
}
function swap(sel, html) { var el = $(sel); if (el) { el.innerHTML = html; mount(); } }

/* ---------------------------------------------------------------- signing in to a service */
function signinForm(text) {
  $("#nav").innerHTML = ""; $("#who").textContent = ""; $("#folio").textContent = "";
  $("#view").innerHTML = '<form class="card signin" data-form="signin"><span class="mark">' + ico("lock") + '</span><h1>Sign in</h1><div class="f"><label for="token">Access token</label><input id="token" class="field" name="token" type="password" required autocomplete="off"' + (text ? ' aria-invalid="true" aria-describedby="token-bad"' : "") + "></div>" + (text ? '<p id="token-bad" class="t-bad" role="alert">' + esc(text) + "</p>" : "") + '<button class="btn primary">Sign in</button></form>';
  $("#token").focus();
}
function signOut() { try { sessionStorage.removeItem("lift"); } catch (e) {} auth.token = null; D = null; signinForm(); }
function start() {
  if (D) { calReset(); return render(); }
  $("#view").innerHTML = '<h1 class="vh" role="status">Loading</h1><div class="card bones" style="height:44px;width:220px"></div><div class="grid g4">' + '<div class="card bones" style="height:98px"></div>'.repeat(4) + '</div><div class="grid g-side"><div class="card bones" style="height:320px"></div><div class="card bones" style="height:320px"></div></div>';
  api("GET", "/api/signin").then(function (x) {
    auth.mode = x.mode;
    try { auth.token = sessionStorage.getItem("lift"); } catch (e) {}
    if (auth.mode === "token" && !auth.token) return signinForm();
    return load().then(function () { render(); });
  }).catch(function (e) {
    if (e.code === 401 && auth.mode === "token") return signinForm("That token isn\u2019t valid.");
    $("#view").innerHTML = '<div class="card solo">' + empty("plug", esc(e.message), '<button class="btn" data-act="again">' + ico("rotate-ccw") + "Try again</button>") + "</div>";
  });
}

/* ---------------------------------------------------------------- events */
var CLICK = {
  skip: function (_, ev) { ev.preventDefault(); $("#view").focus(); },
  again: start, signout: function () { flushSign().then(signOut); },
  clear: function () { S.q = S.show = ""; render(); },
  show: function (t) { S.show = t.dataset.k; render("#" + t.id); },
  sample: function (t) { var x = D.examples[+t.dataset.i]; readText(x.file, x.csv); },
  copy: function () { (navigator.clipboard ? navigator.clipboard.writeText(summary()) : Promise.reject()).then(function () { toast("Copied"); }, function () { toast("This browser doesn\u2019t allow copying here."); }); },
  arm: function (t) { S.seg[S.id] = item(S.id).e.variants[+t.dataset.i + 1]; render("#" + t.id); },
  submit: function () { act("submit", S.id, undefined, "Submitted to " + holder("decision.sign")); },
  "undo-submit": function () { act("withdraw", S.undo, undefined, "Withdrawn"); },
  withdraw: function () { act("withdraw", S.id, undefined, "Withdrawn"); },
  "undo-sign": function () { if (S.pending) { clearTimeout(S.pending.t); S.pending = null; toast("Not signed"); render(); } },
  "cal-pick": function (t) { C.sel = t.dataset.id; render('.tb[data-id="' + C.sel + '"]'); },
  "cal-undo": function () { if (C.past.length) { C.next.push(C.draft); C.draft = C.past.pop(); toast("Undone"); render(); } },
  "cal-redo": function () { if (C.next.length) { C.past.push(C.draft); C.draft = C.next.pop(); render(); } },
  "cal-auto": function () { var out = E.autoplan(calAll(), D.plan.traffic, D.plan.freezes, D.today).filter(function (t) { return t.status === "planned"; }), k = out.filter(function (t, i) { return t.start !== C.draft[i].start; }).length; if (!k) return toast("Already the best plan"); calSet(out, plural(k, "test") + " moved"); render(); },
  "cal-fix": function (t) { calFix(+t.dataset.i); render(); },
  "cal-del": function () { var id = C.sel; C.sel = null; calSet(C.draft.filter(function (t) { return t.id !== id; }), id + " removed"); render(); },
  "cal-save": function () { act("plan", null, { tests: C.draft.map(function (t) { var o = Object.assign({}, t); if (o.days === undefined) delete o.days; return o; }), version: C.version }, "Saved").then(function (ok) { if (ok) { calReset(); render(); } }); },
  sync: function () { act("sync", null, undefined, "Sync queued"); },
  retry: function (t) { act("retry", t.dataset.id, undefined, "Queued again"); },
  drop: function (t) { act("drop", t.dataset.id, undefined, "Dropped"); }
};
document.addEventListener("click", function (ev) {
  var t = ev.target.closest("[data-act]"); if (!t || drag.moved) return;
  if (CLICK[t.dataset.act]) CLICK[t.dataset.act](t, ev);
});
document.addEventListener("submit", function (ev) {
  var f = ev.target.closest("[data-form]"); if (!f) return;
  ev.preventDefault();
  var k = f.dataset.form, id = f.dataset.id, val = function (n) { return f.elements[n] ? f.elements[n].value.trim() : ""; };
  if (k === "signin") { auth.token = val("token"); return load().then(function () { try { sessionStorage.setItem("lift", auth.token); } catch (e) {} render(); }, function (e) { signinForm(e.code === 401 ? "That token isn\u2019t valid." : e.message); }); }
  if (k === "paste") return f.elements.csv.value.trim() ? readText("Pasted rows", f.elements.csv.value) : null;
  if (k === "options") return; // each field is read when it changes
  if (k === "plan") return planAdd();
  if (k === "sign") {
    var d = val("decision"), why = val("reason"), over = d !== item(id).a.verdict;
    if (over && why.split(/\s+/).length < 5) { $("#why").focus(); return toast("Give the reason in a sentence. It goes in the post."); }
    return signSoon(id, { decision: d, reason: over ? why : "" });
  }
  if (!val("reason")) return;
  act(k, id, { reason: val("reason") }, { pause: "Paused", restart: "Restarted", stop: "Stopped" }[k]);
});
document.addEventListener("input", function (ev) {
  var t = ev.target, k = t.dataset.in;
  if (k === "q") { S.q = t.value; swap("#rows", deskRows()); }
  if (k === "stop") { var it = item(S.id); S.stop[S.id] = +t.value; swap("#lift", chart(liftChart(it))); $("#read").innerHTML = readout(it); }
  if (k === "alpha") { S.alpha = +t.value / 100; $("#alphav").textContent = S.alpha.toFixed(2); swap("#year", yearHTML()); }
  if (k === "note") S.notes[S.id + ":" + t.dataset.note] = t.value;
  if (k === "why") S.sign[S.id] = { decision: t.form.elements.decision.value, reason: t.value };
  if (t.dataset.plan) {
    var p = t.dataset.plan;
    S.plan[p] = t.type === "checkbox" ? t.checked : p === "surface" || p === "name" ? t.value : +t.value;
    if ($("#o-" + p)) $("#o-" + p).textContent = t.value + t.dataset.unit;
    if (p !== "name") { swap("#planout", planHTML()); swap("#planmore", planMore()); }
  }
});
document.addEventListener("change", function (ev) {
  var t = ev.target, k = t.dataset.in;
  if (k === "user") { flushSign(); calReset(); S.user = t.value; if (D.live) load().then(function () { render(); }); else render(); }
  if (k === "dec") { S.sign[S.id] = { decision: t.value, reason: $("#why").value }; $("#whybox").hidden = t.value === item(S.id).a.verdict; }
  if (k === "file") readFile(t.files[0]);
  if (t.dataset.read) { R[t.dataset.read] = t.dataset.read === "mde" ? +t.value : t.value; if (t.dataset.read === "control") R.split = ""; readAgain("#" + t.id); }
  if (t.dataset.cal) calEdit(t.dataset.cal, t);
  if (t.dataset.set) {
    if (!t.checkValidity() || t.value === "") { toast("That value isn\u2019t allowed here."); return render(); }
    act("setting", t.dataset.set, { value: t.type === "number" ? +t.value : t.value }, "Saved");
  }
});

/* drag a bar along the calendar */
var drag = { el: null, moved: false };
document.addEventListener("pointerdown", function (ev) {
  var t = ev.target.closest && ev.target.closest(".tb.mv"); drag.moved = false;
  if (t && ev.button === 0) { drag.el = t; drag.x = ev.clientX; drag.days = 0; }
});
document.addEventListener("pointermove", function (ev) {
  if (!drag.el) return;
  var dx = ev.clientX - drag.x, t = C.draft.find(function (x) { return x.id === drag.el.dataset.id; });
  if (!drag.moved && Math.abs(dx) < 4) return;
  drag.moved = true; drag.days = Math.round(dx / +drag.el.dataset.ppd);
  drag.el.style.transform = "translateX(" + drag.days * drag.el.dataset.ppd + "px)";
  tip(dnum(Math.max(E.day(D.today) + 1, E.day(t.start) + drag.days)), ev.clientX, ev.clientY);
});
function drop(ev) {
  if (!drag.el) return;
  var id = drag.el.dataset.id, days = drag.moved && ev.type === "pointerup" ? drag.days : 0;
  drag.el.style.transform = ""; drag.el = null; tip();
  if (days) calShift(id, days);
  setTimeout(function () { drag.moved = false; }, 0);
}
document.addEventListener("pointerup", drop);
document.addEventListener("pointercancel", drop);
document.addEventListener("keydown", function (ev) {
  var t = ev.target.closest && ev.target.closest(".tb.mv");
  if (t && (ev.key === "ArrowLeft" || ev.key === "ArrowRight")) { ev.preventDefault(); calShift(t.dataset.id, (ev.key === "ArrowLeft" ? -1 : 1) * (ev.shiftKey ? 7 : 1)); }
  if (ev.key === "Escape") tip();
});

/* a file dropped anywhere on the Read page */
["dragover", "drop"].forEach(function (type) {
  document.addEventListener(type, function (ev) {
    if (S.view !== "read" || !ev.dataTransfer || Array.from(ev.dataTransfer.types).indexOf("Files") < 0) return;
    ev.preventDefault(); $("#view").classList.toggle("over", type === "dragover");
    if (type === "drop") readFile(ev.dataTransfer.files[0]);
  });
});
document.addEventListener("dragleave", function (ev) { if (!ev.relatedTarget) $("#view").classList.remove("over"); });

/* hover text */
function tip(text, x, y) {
  var el = $("#tip"); if (!text) { el.hidden = true; return; }
  el.textContent = text; el.hidden = false;
  var w = el.offsetWidth, h = el.offsetHeight;
  el.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, x + 14)) + "px"; el.style.top = (y + h + 24 > window.innerHeight ? y - h - 12 : y + 16) + "px";
}
document.addEventListener("pointerover", function (ev) { if (drag.el) return; var t = ev.target.closest && ev.target.closest("[data-tip]"); if (t) tip(t.dataset.tip, ev.clientX, ev.clientY); else tip(); });

window.addEventListener("hashchange", function () {
  var was = S.view + "/" + S.id;
  render();
  if (S.view !== "exp" || S.view + "/" + S.id !== was) window.scrollTo(0, 0); // changing a tab of one test keeps the place
});
window.addEventListener("pagehide", flushSign);
window.addEventListener("beforeunload", function (ev) { if (D && C.draft && calDirty()) ev.preventDefault(); });
var width = window.innerWidth;
window.addEventListener("resize", function () { if (window.innerWidth !== width) { width = window.innerWidth; clearTimeout(render.t); render.t = setTimeout(mount, 120); } });

// A link can open a state: #exp/E-103?stop=5 puts the slider on day 5, ?as=jonah reads as Jonah.
(location.hash.split("?")[1] || "").split("&").forEach(function (kv) {
  var p = kv.split("="), id = (location.hash.match(/exp\/(E-\d+)/) || [])[1];
  if (p[0] === "as" && D && own(D.users, p[1])) S.user = p[1];
  if (p[0] === "stop" && id && D && item(id)) S.stop[id] = Math.max(1, Math.min(item(id).a.series.length, Math.round(+p[1]) || 1));
});
start();
