/* Shared by every view: formatting, state, permissions, and the actions. In the demo an action
   changes the data in this page; on the service it calls the API and reads the page again. */
var P = window.LiftPlanner, E = window.LiftEngine, D = window.LIFT;
var S = { user: "ana", view: "registry", sub: "", id: null, stop: {}, seg: {}, q: "", show: "", alpha: 0.05, sign: {}, notes: {}, undo: null, pending: null, busy: false,
  plan: { base: 3.2, mde: 8, surface: "Product page", share: 100, arms: 2, looks: 4, cuped: true, alpha: 0.05, power: 0.8, name: "", value: 3 } };
var auth = { mode: null, token: null };

function own(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
function $(s) { return document.querySelector(s); }
function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
function pct(x, d) { var v = (Math.abs(x) * 100).toFixed(d == null ? 1 : d); return (+v === 0 ? "" : x < 0 ? "\u2212" : "+") + v + "%"; }
function rate(x) { return (x * 100).toFixed(2) + "%"; }
function int(n) { return Math.round(n).toLocaleString("en-US"); }
function pv(p) { return p < 0.001 ? "<\u20090.001" : p.toFixed(3); }
function pct2(ci) { return pct(ci[0]) + " to " + pct(ci[1]); }
var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function dshort(iso) { var p = iso.split("-"); return +p[2] + " " + MONTHS[+p[1] - 1]; }
function dnum(n) { return dshort(E.iso(n)); }
function plural(n, one, many) { return n + " " + (n === 1 ? one : many || one + "s"); }
function who(u) { return D.users[u] ? D.users[u].name : u; }
function item(id) { return D.items.find(function (x) { return x.e.id === id; }); }

function can(perm) {
  var i = D.roles.roles.indexOf((D.users[S.user] || {}).role), row = D.roles.actions[perm];
  return i >= 0 && !!(row && row[i]);
}
function holder(perm) { // who can do it, for "With ..." lines
  var u = Object.keys(D.users).find(function (k) { return D.roles.actions[perm][D.roles.roles.indexOf(D.users[k].role)]; });
  return u ? who(u) : "";
}

/* where a test is, in one word */
function stage(it) {
  if (it.exp && (it.exp.status === "running" || it.exp.status === "paused")) return it.exp.status;
  return it.decision ? { "awaiting analyst": "submit", "awaiting sign-off": "sign", signed: "signed", posted: "posted" }[it.decision.status] : "reading";
}
var STAGE = { running: "Running", paused: "Paused", submit: "To submit", sign: "To sign", signed: "Signed", posted: "Posted", reading: "Being read" };
function verdictOf(it) { var d = it.decision; return d && d.decision ? d.decision : it.a.verdict; }
var SHORT = { invalid: "Invalid", running: "Running" };
var TONE = { ship: "good", dont_ship: "bad", keep_running: "warn", invalid: "bad", no_win: "", running: "accent" };
var MARK = { ship: "circle-check", dont_ship: "circle-x", keep_running: "hourglass", invalid: "triangle-alert", no_win: "equal", running: "activity" };
var STEP = { running: ["accent", "activity"], paused: ["warn", "pause"], submit: ["accent", "send"], sign: ["warn", "pen-line"], signed: ["", "badge-check"], posted: ["", "check"], reading: ["", "clock"] };

/* ---------------------------------------------------------------- pieces every view uses */
function badge(text, tone, icon) { return '<span class="badge ' + (tone || "") + '">' + (icon ? ico(icon) : "") + esc(text) + "</span>"; }
function vname(v) { return (SHORT[v] || D.verdicts[v] || v).replace("'", "\u2019"); }
function verdict(v) { return badge(vname(v), TONE[v], MARK[v]); }
function stageBadge(st) { return badge(STAGE[st], STEP[st][0], STEP[st][1]); }
function tile(icon, tone) { return '<span class="tile ' + (tone || "") + '">' + ico(icon) + "</span>"; }
function chip(icon, text) { return '<h2 class="chip"><span class="ico">' + ico(icon) + "</span>" + esc(text) + "</h2>"; }
function pageHead(title, sub, right) { return '<header class="head"><div class="grow"><h1>' + esc(title) + "</h1>" + (sub ? "<p>" + sub + "</p>" : "") + "</div>" + (right || "") + "</header>"; }
function kpi(name, value, note, color) { return '<div class="card kpi"><div class="label"><span class="pip" style="--c:' + color + '"></span>' + name + '</div><div class="row"><div class="value">' + value + "</div>" + (note || "") + "</div></div>"; }
function meter(share) { return '<div class="meter"><i style="width:' + Math.round(Math.max(0, Math.min(1, share)) * 100) + '%"></i></div>'; }
function empty(icon, text, more) { return '<div class="empty">' + tile(icon, "accent") + "<p>" + text + "</p>" + (more || "") + "</div>"; }
function initials(name) { return name.split(/\s+/).map(function (w) { return w[0]; }).slice(0, 2).join(""); }
function first(name) { return name.split(" ")[0]; }
function openAlerts(id) { return D.alerts.filter(function (a) { return a.exp === id && a.status === "open"; }); }

function toast(text, undo) {
  var el = $("#toast");
  el.innerHTML = "<span>" + esc(text) + "</span>" + (undo ? '<button data-act="' + undo + '">Undo</button>' : "");
  el.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(function () { el.classList.remove("show"); }, undo ? 6000 : 3500);
}

/* ---------------------------------------------------------------- the service */
function headers() {
  var h = { "Content-Type": "application/json" };
  if (auth.mode === "token") h.Authorization = "Bearer " + auth.token;
  if (auth.mode === "demo") h["X-User"] = S.user;
  return h;
}
function api(method, path, body) {
  return fetch(path, { method: method, keepalive: method !== "GET", headers: headers(), body: body === undefined ? undefined : JSON.stringify(body) }).then(function (r) {
    return r.json().catch(function () { return {}; }).then(function (x) {
      if (!r.ok) { var e = new Error(typeof x.detail === "string" ? x.detail : "The service refused that."); e.code = r.status; throw e; }
      return x;
    });
  }, function () { throw new Error("The service isn\u2019t answering."); });
}
function load() { return api("GET", "/api/page").then(function (x) { var keep = D && C.draft && calDirty(); D = x; S.user = x.user; if (!keep) calReset(); }); }

/* ---------------------------------------------------------------- actions */
function stampNow() { return new Date(Date.parse(D.today + "T12:00:00Z")).toUTCString().slice(0, 3) + " " + dshort(D.today); }
function note(action, target, detail) { D.audit.unshift({ at: stampNow(), actor: S.user, action: action, target: target, detail: detail || {}, hash: "" }); }
function need(perm) { if (!can(perm)) { note("refused", perm, { why: who(S.user) + " can\u2019t do this" }); throw new Error("Only " + holder(perm) + " can do this."); } }
var LOCAL = {
  submit: function (id) { need("decision.submit"); Object.assign(item(id).decision, { status: "awaiting sign-off", submitted_by: S.user, submitted_at: stampNow() }); note("decision.submitted", id, { verdict: item(id).a.verdict }); },
  withdraw: function (id) { need("decision.submit"); Object.assign(item(id).decision, { status: "awaiting analyst", submitted_by: null, submitted_at: null }); note("decision.withdrawn", id); },
  sign: function (id, b) {
    need("decision.sign");
    var it = item(id), over = b.decision !== it.a.verdict;
    Object.assign(it.decision, { status: "posted", decision: b.decision, override: over, override_reason: b.reason, signed_by: S.user, signed_at: stampNow(), posted_at: stampNow() });
    note("decision.signed", id, { decision: b.decision, override: over });
  },
  pause: function (id, b) { need("experiment.pause"); Object.assign(item(id).exp, { status: "paused", paused_by: S.user, paused_at: stampNow(), pause_reason: b.reason }); note("experiment.paused", id, { why: b.reason }); },
  restart: function (id, b) {
    need("experiment.restart");
    var it = item(id);
    Object.assign(it.exp, { status: "running", restarted_at: stampNow(), fix: b.reason, set_aside: it.a.days, extended: null });
    var zero = Object.assign({}, it.a.best.res, { rel: 0, rel_ci: [0, 0], p: 1 }); // the count starts again; the old days are set aside
    Object.assign(it.a, { days: 0, have: 0, series: [], comparisons: [], looks: null, segments: null, mix: null, best: Object.assign({}, it.a.best, { res: zero }) });
    it.daily = []; it.checks = []; it.a.checks = it.a.checks.filter(function (c) { return c.id === "power"; });
    D.alerts.forEach(function (x) { if (x.exp === id) x.status = "resolved"; });
    note("experiment.restarted", id, { why: b.reason });
  },
  stop: function (id, b) {
    need("experiment.stop");
    var it = item(id), a = it.a, m = "Stopped on day " + a.days + " with " + int(a.have) + " of " + int(a.need) + " users per variant.";
    it.exp.status = "stopped"; note("experiment.stopped", id, { why: b.reason });
    a.verdict = "keep_running"; a.label = D.verdicts.keep_running; a.why = a.days ? "Stopped before it had enough users." : "Stopped before any users arrived.";
    a.checks.forEach(function (c) { if (c.id === "peeking") { c.ok = false; c.text = "Stopped after " + a.days + " of " + it.e.planned_days + " planned days without enough users. A test that allows peeking gives p = " + a.series[a.series.length - 1].seq_p.toFixed(2) + "."; } });
    D.alerts.forEach(function (x) { if (x.exp === id) x.status = "resolved"; });
    it.memo = { use: { verdict: "keep_running", headline: "Stopped early: not enough users to read", body: m }, held_back: false, problems: [] };
    it.decision = { id: id, status: "awaiting analyst", verdict: a.verdict, analysed_at: stampNow(), memo: it.memo.use };
  },
  plan: function (_, b) { need("plan.edit"); D.plan.tests = D.plan.tests.filter(function (t) { return t.status !== "planned"; }).concat(b.tests); D.plan.version++; note("plan.saved", "plan", { tests: b.tests.length }); },
  setting: function (k, b) { need("settings.edit"); note("setting.changed", "setting:" + k, { from: D.service[k], to: b.value }); D.service[k] = b.value; }
};
var REMOTE = {
  submit: function (id) { return api("POST", "/api/decisions/" + id + "/submit"); },
  withdraw: function (id) { return api("POST", "/api/decisions/" + id + "/withdraw"); },
  sign: function (id, b) { return api("POST", "/api/decisions/" + id + "/sign", b); },
  plan: function (_, b) { return api("PUT", "/api/plan", b); },
  setting: function (k, b) { return api("PUT", "/api/settings/" + k, b); },
  sync: function () { return api("POST", "/api/sync"); },
  retry: function (id) { return api("POST", "/api/errors/" + id + "/retry"); },
  drop: function (id) { return api("POST", "/api/errors/" + id + "/drop"); }
};
["pause", "restart", "stop"].forEach(function (k) { REMOTE[k] = function (id, b) { return api("POST", "/api/experiments/" + id + "/" + k, b); }; });

function act(kind, id, body, done) {
  if (S.busy) return Promise.resolve(false);
  S.busy = true;
  var job = D.live ? REMOTE[kind](id, body).then(load) : new Promise(function (ok) { LOCAL[kind](id, body || {}); ok(); });
  return job.then(function () { delete S.notes[id + ":" + kind]; if (kind === "submit") S.undo = id; if (done) toast(done, kind === "submit" ? "undo-submit" : null); return true; },
    function (e) {
      if (e.code === 401) signOut();
      toast(e.message);
      return e.code === 409 ? load().then(function () { return false; }, function () { return false; }) : false; // someone else got there first: show what is true now
    })
    .then(function (ok) { S.busy = false; render(); return ok; });
}

/* Signing posts to the team, so it waits five seconds for an undo. Closing the page signs at once. */
function signSoon(id, body) {
  flushSign();
  S.pending = { id: id, body: body, t: setTimeout(flushSign, 5000) };
  toast("Signing: " + D.verdicts[body.decision], "undo-sign");
  render();
}
function flushSign() {
  var p = S.pending; if (!p) return Promise.resolve();
  if (S.busy) { p.t = setTimeout(flushSign, 200); return Promise.resolve(); } // another action is on its way: sign right after it
  clearTimeout(p.t); S.pending = null;
  return act("sign", p.id, p.body, "Signed and posted to " + D.service.channel).then(function (ok) { if (ok && D.live) setTimeout(function () { load().then(render); }, 7000); });
}
