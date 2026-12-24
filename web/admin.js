/* Admin: how verdicts are decided, the proof, and what the service has been doing. */
var TABS = [["rules", "Rules"], ["evals", "Evals"], ["jobs", "Jobs"], ["audit", "Audit"], ["roles", "Roles"], ["settings", "Settings"]];
var EVAL = {
  only_the_planted_segment_differs: "Only the planted segment differs", split_traced_to_the_bots: "Broken split traced to the bots", only_the_planted_interaction_found: "Only the planted interaction found",
  early_stop_on_a_planned_look_counts: "Early stop on a planned look counts, a peek doesn\u2019t", reversal_from_a_ramp_caught: "Reversal from a ramp-up caught", expected_total_beats_claimed: "Expected total closer to the truth than claimed",
  holdout_contradicts_the_claim: "Holdout rules out the claimed total", auto_plan_breaks_no_rule: "Automatic plan breaks no rule", running_tests_cant_be_decided: "Running tests can\u2019t be decided", sign_off_needs_submission: "Sign-off needs a submission",
  only_approver_signs: "Only the Head of Growth signs", override_needs_a_reason: "Going against the analysis needs a reason", invalid_test_cant_ship: "An invalid test can\u2019t ship", no_post_before_sign_off: "Nothing posted before sign-off",
  post_is_idempotent: "Posted once, even when retried", override_is_visible_in_post: "Overrides show in the post", held_back_memo_never_posted: "Held-back memos are never posted"
};
function panel(icon, name, body, right) { return '<section class="card flush"><div class="card-head">' + chip(icon, name) + (right || "") + "</div>" + body + "</section>"; }
var PERM = { "experiment.pause": "Pause a test", "experiment.restart": "Restart a test", "experiment.stop": "Stop a test", "decision.submit": "Submit a decision", "decision.sign": "Sign a decision", "plan.edit": "Edit the calendar", "sync.run": "Run a sync", "errors.manage": "Retry failed jobs", "settings.edit": "Change settings", read: "Read" };
var JOB = { "export.sync": "Daily sync", "analysis.run": "Analysis", "memo.post": "Memo post", notify: "Notice" };
var ADMIN = {
  rules: function () {
    var s = D.settings, r = [["Users not split as planned", "p under " + D.service.srm_p, "invalid"], ["Groups differed before the test", "p under " + D.service.srm_p, "invalid"], ["Not enough users yet", "running", "running"], ["Stopped early, not on a planned look past its boundary", "under the planned sample", "keep_running"],
      ["Refund rate worse", "p under " + s.alpha + " and over " + pct(D.service.guardrail_tolerance, 0), "dont_ship"], ["Conversion lower", "adjusted p under " + s.alpha, "dont_ship"], ["Lift gone after the first week", "later interval includes 0", "dont_ship"], ["No lift left after adjusting", "adjusted p " + s.alpha + " or more", "no_win"], ["None of the above", "", "ship"]];
    return panel("gavel", "Verdict rules", '<ol class="list steps">' + r.map(function (x, i) { return '<li><span class="step">' + (i + 1) + '</span><div class="grow"><b>' + x[0] + "</b>" + (x[1] ? '<span class="sub">' + x[1] + "</span>" : "") + "</div>" + verdict(x[2]) + "</li>"; }).join("") + "</ol>", '<span class="muted small">The first that applies decides</span>');
  },
  evals: function () {
    var V = D.evals, ok = function (x, y, n) { return x ? badge(y, "good", "check") : badge(n, "bad", "x"); };
    function list(o) { return '<ul class="list">' + Object.keys(o).map(function (k) { return '<li><span class="grow">' + esc(EVAL[k] || k) + "</span>" + ok(o[k], "Holds", "Fails") + "</li>"; }).join("") + "</ul>"; }
    var good = function (xs) { return xs.filter(Boolean).length + " of " + xs.length; }, vals = function (o) { return Object.keys(o).map(function (k) { return o[k]; }); };
    return '<div class="grid g4">' + kpi("Verdicts", good(V.verdicts.map(function (v) { return v.ok; })), "", "var(--a1)") + kpi("Statistics", good(vals(V.engine)), "", "var(--a2)") + kpi("Memos", good(V.memos.map(function (m) { return m.ok; })), "", "#d97706") + kpi("Workflow", good(vals(V.guards)), "", "var(--good)") + "</div>" +
      '<div class="grid g2 proof" style="align-items:start"><div class="stack">' + panel("flask-conical", "Verdicts", '<ul class="list">' + V.verdicts.map(function (v) { return '<li><a class="grow" href="#exp/' + v.id + '">' + esc(item(v.id) ? item(v.id).e.name : v.id) + "</a>" + verdict(v.got) + ok(v.ok, "Matches", "Wrong") + "</li>"; }).join("") + "</ul>") + panel("git-branch", "Workflow", list(V.guards)) + "</div>" +
      '<div class="stack">' + panel("chart-line", "Statistics", list(V.engine)) + panel("file-text", "Memos", '<ul class="list">' + V.memos.map(function (m) { return '<li><div class="grow"><b>' + m.id + '</b><span class="sub">' + esc(m.planted ? "Planted: " + m.planted : "Clean") + "</span></div>" + ok(m.ok, m.held_back ? "Held back" : "Passed", "Missed") + "</li>"; }).join("") + "</ul>") + "</div></div>";
  },
  jobs: function () {
    var J = D.jobs, adm = can("errors.manage"), sum = function (k) { return J.kinds.reduce(function (a, x) { return a + x[k]; }, 0); };
    return '<div class="grid g4">' + kpi("Done", int(sum("done")), "", "var(--good)") + kpi("Retried", sum("retried"), "", "#d97706") + kpi("Waiting", sum("waiting"), "", "var(--a2)") + kpi("Failed", sum("dead"), "", "var(--bad)") + "</div>" +
      '<div class="grid g-side"><div class="stack">' + panel("refresh-cw", "Jobs", '<table class="t"><thead><tr><th>Kind</th><th class="r">Done</th><th class="r">Retried</th><th class="r">Waiting</th><th class="r">Failed</th></tr></thead><tbody>' + J.kinds.map(function (k) { return '<tr><td class="name"><b>' + esc(JOB[k.kind] || k.kind) + '</b></td><td class="r" data-h="Done">' + k.done + '</td><td class="r" data-h="Retried">' + k.retried + '</td><td class="r" data-h="Waiting">' + k.waiting + '</td><td class="r" data-h="Failed">' + (k.dead ? badge(k.dead, "bad") : 0) + "</td></tr>"; }).join("") + "</tbody></table>", D.live && can("sync.run") ? '<button class="btn sm end" data-act="sync">' + ico("refresh-cw") + "Sync now</button>" : "") +
      panel("triangle-alert", "Failures", J.failures.length ? '<ul class="list">' + J.failures.map(function (f) { return "<li>" + tile(f.status === "done" ? "check" : "triangle-alert", f.status === "done" ? "good" : f.status === "dead" ? "bad" : "warn") + '<div class="grow"><b>' + esc(JOB[f.kind] || f.kind) + " " + esc(f.what || "") + '</b><span class="sub">' + esc(f.at) + ", " + esc(f.error) + "</span></div>" + (f.status === "dead" ? (adm && D.live ? '<span class="btns"><button class="btn sm" data-act="retry" data-id="' + f.id + '">Retry</button><button class="btn sm" data-act="drop" data-id="' + f.id + '">Drop</button></span>' : badge("Failed", "bad")) : badge(f.status === "done" ? "Done on try " + f.attempts : "Retrying", f.status === "done" ? "" : "warn")) + "</li>"; }).join("") + "</ul>" : empty("check", "No failures")) + "</div>" +
      panel("plug", "Integrations", '<ul class="list">' + D.integrations.map(function (a) { return "<li>" + tile("plug", "accent") + '<div class="grow"><b>' + esc(a.name) + '</b><span class="sub">' + plural(a.calls, "call") + "</span></div>" + badge(a.mode) + "</li>"; }).join("") + "</ul>") + "</div>";
  },
  audit: function () {
    return panel("scroll-text", "Audit log", '<table class="t"><thead><tr><th>Who</th><th>What</th><th>Detail</th><th>When</th><th>Hash</th></tr></thead><tbody>' + D.audit.slice(0, 60).map(function (e) {
      var d = e.detail || {}, x = d.why || d.error || d.fix || (d.verdict || d.decision ? D.verdicts[d.decision || d.verdict] : "") || (d.to !== undefined ? d.from + " to " + d.to : "") || (d.look ? "look " + d.look + ", z " + d.z + ", boundary " + d.bound : "") || (d.until_day ? "to day " + d.until_day : "");
      var perm = e.action === "refused" && D.roles.actions[e.target];
      if (perm) x = "Only " + D.roles.roles.filter(function (_, i) { return perm[i]; }).join(" or ") + " can";
      var name = e.action.replace(/[._]/g, " ");
      return '<tr><td class="nw"><span class="btns" style="flex-wrap:nowrap"><span class="avatar">' + (D.users[e.actor] ? esc(initials(who(e.actor))) : ico("settings")) + "</span>" + esc(D.users[e.actor] ? who(e.actor) : e.actor === "system" ? "System" : e.actor) + '</span></td><td class="wide">' + (e.action === "refused" ? badge("Refused", "bad", "x") : '<b class="nw">' + esc(name.charAt(0).toUpperCase() + name.slice(1)) + "</b>") + '<span class="sub">' + esc((perm && PERM[e.target]) || e.target || "") + '</span></td><td class="wide">' + esc(String(x).slice(0, 160)) + '</td><td class="nw muted">' + esc(e.at) + '</td><td class="muted small push">' + esc(e.hash || "demo") + "</td></tr>";
    }).join("") + "</tbody></table>", '<span class="end">' + (D.verify.ok ? badge("Hash chain intact", "good", "shield-check") : badge("Hash chain broken", "bad", "triangle-alert")) + "</span>");
  },
  roles: function () {
    var R = D.roles;
    return panel("lock", "Roles", '<div class="scroll" tabindex="0" role="region" aria-label="Roles"><table class="t keep"><thead><tr><th>Action</th>' + R.roles.map(function (r) { return '<th class="c">' + esc(r) + "</th>"; }).join("") + "</tr></thead><tbody>" + Object.keys(R.actions).map(function (p) { return '<tr><td class="nw"><b>' + esc(PERM[p] || p) + "</b></td>" + R.actions[p].map(function (y) { return '<td class="c">' + (y ? '<span class="yes">' + ico("check") + '<span class="vh">yes</span></span>' : '<span class="vh">no</span>') + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>");
  },
  settings: function () {
    var ok = can("settings.edit"), F = [["sync_hour", "Daily sync, UTC hour", 0, 23, 1], ["srm_p", "Split alert, p under", 0.000001, 0.05, "any"], ["guardrail_alpha", "Refund alert, p under", 0.001, 0.2, "any"], ["guardrail_tolerance", "Refund tolerance", 0, 1, 0.01], ["channel", "Channel"]];
    return '<section class="card" style="max-width:640px"><div class="card-head">' + chip("settings", "Settings") + (ok ? "" : badge(holder("settings.edit") + " can change these", "", "lock")) + '</div><div class="fields two">' + F.map(function (f) { return '<div class="f' + (f[0] === "channel" ? " full" : "") + '"><label for="s-' + f[0] + '">' + f[1] + '</label><input id="s-' + f[0] + '" class="field" data-set="' + f[0] + '" value="' + esc(D.service[f[0]]) + '"' + (f.length > 2 ? ' type="number" min="' + f[2] + '" max="' + f[3] + '" step="' + f[4] + '"' : ' pattern="#[a-z0-9_\\-]{1,80}" required') + (ok ? "" : " disabled") + "></div>"; }).join("") + "</div></section>";
  }
};
function viewAdmin() {
  var tab = own(ADMIN, S.sub) ? S.sub : "rules";
  return pageHead("Admin", "", '<nav class="seg" aria-label="Admin">' + TABS.map(function (t) { return '<a id="tab-' + t[0] + '" href="#admin/' + t[0] + '"' + (t[0] === tab ? ' aria-current="page"' : "") + ">" + t[1] + "</a>"; }).join("") + "</nav>") + ADMIN[tab]();
}
