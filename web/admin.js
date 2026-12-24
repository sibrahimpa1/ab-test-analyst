/* Admin: how verdicts are decided, the proof, and what the service has been doing. */
var TABS = [["rules", "Rules"], ["evals", "Evals"], ["jobs", "Jobs"], ["audit", "Audit"], ["roles", "Roles"], ["settings", "Settings"]];
var EVAL = {
  only_the_planted_segment_differs: "Only the planted segment differs", split_traced_to_the_bots: "Broken split traced to the bots", only_the_planted_interaction_found: "Only the planted interaction found",
  early_stop_on_a_planned_look_counts: "Early stop on a planned look counts, a peek doesn\u2019t", reversal_from_a_ramp_caught: "Reversal from a ramp-up caught", expected_total_beats_claimed: "Expected total closer to the truth than claimed",
  holdout_contradicts_the_claim: "Holdout rules out the claimed total", auto_plan_breaks_no_rule: "Automatic plan breaks no rule", running_tests_cant_be_decided: "Running tests can\u2019t be decided", sign_off_needs_submission: "Sign-off needs a submission",
  only_approver_signs: "Only the Head of Growth signs", override_needs_a_reason: "Going against the analysis needs a reason", invalid_test_cant_ship: "An invalid test can\u2019t ship", no_post_before_sign_off: "Nothing posted before sign-off",
  post_is_idempotent: "Posted once, even when retried", override_is_visible_in_post: "Overrides show in the post", held_back_memo_never_posted: "Held-back memos are never posted"
};
var ADMIN = {
  rules: function () {
    var s = D.settings, r = [["Users not split as planned", "p under " + D.service.srm_p, "invalid"], ["Groups differed before the test", "p under " + D.service.srm_p, "invalid"], ["Not enough users yet", "running", "running"], ["Stopped early, not on a planned look past its boundary", "under the planned sample", "keep_running"],
      ["Refund rate worse", "p under " + s.alpha + " and over " + pct(D.service.guardrail_tolerance, 0), "dont_ship"], ["Conversion lower", "adjusted p under " + s.alpha, "dont_ship"], ["Lift gone after the first week", "later interval includes 0", "dont_ship"], ["No lift left after adjusting", "adjusted p " + s.alpha + " or more", "no_win"], ["None of the above", "", "ship"]];
    return '<p class="sub">The first rule that applies decides.</p><table class="t"><thead><tr><th>If</th><th>Threshold</th><th>Verdict</th></tr></thead><tbody>' + r.map(function (x) { return '<tr><td data-h="If">' + x[0] + '</td><td data-h="Threshold">' + x[1] + '</td><td data-h="Verdict">' + verdict(x[2]) + "</td></tr>"; }).join("") + "</tbody></table>";
  },
  evals: function () {
    var V = D.evals, ok = function (x, y, n) { return x ? '<span class="v-ship">' + y + "</span>" : '<span class="bad">' + n + "</span>"; };
    function list(o) { return '<table class="t"><tbody>' + Object.keys(o).map(function (k) { return "<tr><td>" + esc(EVAL[k] || k) + '</td><td class="r">' + ok(o[k], "Holds", "Fails") + "</td></tr>"; }).join("") + "</tbody></table>"; }
    return '<p class="sub">Simulated tests with a known truth. ' + ok(V.ok, "All pass", "Failing") + '</p><div class="two"><section><h2>Verdicts</h2><table class="t"><tbody>' + V.verdicts.map(function (v) { return '<tr><td><a href="#exp/' + v.id + '">' + v.id + "</a></td><td>" + verdict(v.got) + '</td><td class="r">' + ok(v.ok, "Matches", "Wrong") + "</td></tr>"; }).join("") + "</tbody></table></section><section><h2>Statistics</h2>" + list(V.engine) +
      '</section><section><h2>Memos</h2><table class="t"><tbody>' + V.memos.map(function (m) { return "<tr><td>" + m.id + "</td><td>" + esc(m.planted ? "Planted: " + m.planted : "Clean") + '</td><td class="r">' + ok(m.ok, m.held_back ? "Held back" : "Passed", "Missed") + "</td></tr>"; }).join("") + "</tbody></table></section><section><h2>Workflow</h2>" + list(V.guards) + "</section></div>";
  },
  jobs: function () {
    var J = D.jobs, adm = can("errors.manage");
    return '<div class="two"><section><div class="bar"><h2>Jobs</h2>' + (D.live && can("sync.run") ? '<button class="btn ghost" data-act="sync">Sync now</button>' : "") + '</div><table class="t"><thead><tr><th>Kind</th><th class="r">Done</th><th class="r">Retried</th><th class="r">Waiting</th><th class="r">Failed</th></tr></thead><tbody>' + J.kinds.map(function (k) { return '<tr><td class="name">' + esc(k.kind) + '</td><td class="r" data-h="Done">' + k.done + '</td><td class="r" data-h="Retried">' + k.retried + '</td><td class="r" data-h="Waiting">' + k.waiting + '</td><td class="r" data-h="Failed">' + (k.dead ? '<span class="bad">' + k.dead + "</span>" : 0) + "</td></tr>"; }).join("") + "</tbody></table></section>" +
      '<section><h2>Failures</h2><ul class="issues">' + (J.failures.map(function (f) { return "<li><span><b>" + esc(f.kind) + " " + esc(f.what || "") + '</b><span class="sub">' + esc(f.at) + ", " + esc(f.error) + "</span></span>" + (f.status === "dead" ? (adm && D.live ? '<span class="btns"><button class="btn ghost" data-act="retry" data-id="' + f.id + '">Retry</button><button class="btn ghost" data-act="drop" data-id="' + f.id + '">Drop</button></span>' : '<span class="bad">Failed</span>') : '<span class="sub">' + (f.status === "done" ? "Done on try " + f.attempts : "Retrying") + "</span>") + "</li>"; }).join("") || '<li class="empty">None</li>') + "</ul></section>" +
      '<section><h2>Integrations</h2><table class="t"><tbody>' + D.integrations.map(function (a) { return "<tr><td>" + esc(a.name) + '</td><td class="sub">' + esc(a.mode) + '</td><td class="r">' + plural(a.calls, "call") + "</td></tr>"; }).join("") + "</tbody></table></section></div>";
  },
  audit: function () {
    return '<p class="sub">' + (D.verify.ok ? "Hash chain intact" : '<span class="bad">Hash chain broken</span>') + '</p><table class="t"><thead><tr><th>When</th><th>Who</th><th>What</th><th>Detail</th><th>Hash</th></tr></thead><tbody>' + D.audit.slice(0, 60).map(function (e) {
      var d = e.detail || {}, x = d.why || d.error || d.fix || (d.verdict || d.decision ? D.verdicts[d.decision || d.verdict] : "") || (d.to !== undefined ? d.from + " to " + d.to : "") || (d.look ? "look " + d.look + ", z " + d.z + ", boundary " + d.bound : "") || (d.until_day ? "to day " + d.until_day : "");
      return '<tr><td class="nw" data-h="When">' + esc(e.at) + '</td><td class="nw" data-h="Who">' + esc(who(e.actor)) + '</td><td data-h="What">' + (e.action === "refused" ? '<span class="bad">Refused</span>' : esc(e.action.replace(/[._]/g, " "))) + ' <span class="nw">' + esc(e.target || "") + '</span></td><td data-h="Detail">' + esc(String(x).slice(0, 160)) + '</td><td class="sub" data-h="Hash">' + esc(e.hash || "demo") + "</td></tr>";
    }).join("") + "</tbody></table>";
  },
  roles: function () {
    var R = D.roles, N = { "experiment.pause": "Pause a test", "experiment.restart": "Restart a test", "experiment.stop": "Stop a test", "decision.submit": "Submit a decision", "decision.sign": "Sign a decision", "plan.edit": "Edit the calendar", "sync.run": "Run a sync", "errors.manage": "Retry failed jobs", "settings.edit": "Change settings", read: "Read" };
    return '<div class="scroll" tabindex="0" role="region" aria-label="Roles"><table class="t grid"><thead><tr><th>Action</th>' + R.roles.map(function (r) { return '<th class="c">' + esc(r) + "</th>"; }).join("") + "</tr></thead><tbody>" + Object.keys(R.actions).map(function (p) { return "<tr><td>" + esc(N[p] || p) + "</td>" + R.actions[p].map(function (y) { return '<td class="c">' + (y ? '<span aria-label="yes">\u2713</span>' : '<span class="vh">no</span>') + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>";
  },
  settings: function () {
    var ok = can("settings.edit"), F = [["sync_hour", "Daily sync, UTC hour", 0, 23, 1], ["srm_p", "Split alert, p under", 0.000001, 0.05, "any"], ["guardrail_alpha", "Refund alert, p under", 0.001, 0.2, "any"], ["guardrail_tolerance", "Refund tolerance", 0, 1, 0.01], ["channel", "Channel"]];
    return (ok ? "" : '<p class="sub">' + esc(holder("settings.edit")) + ' can change these.</p>') + '<div class="form set">' + F.map(function (f) { return '<label for="s-' + f[0] + '">' + f[1] + '</label><input id="s-' + f[0] + '" data-set="' + f[0] + '" value="' + esc(D.service[f[0]]) + '"' + (f.length > 2 ? ' type="number" min="' + f[2] + '" max="' + f[3] + '" step="' + f[4] + '"' : ' pattern="#[a-z0-9_\\-]{1,80}" required') + (ok ? "" : " disabled") + ">"; }).join("") + "</div>";
  }
};
function viewAdmin() {
  var tab = ADMIN[S.sub] ? S.sub : "rules";
  return '<h1 class="vh">Admin</h1><nav class="tabs" aria-label="Admin">' + TABS.map(function (t) { return '<a href="#admin/' + t[0] + '"' + (t[0] === tab ? ' aria-current="page"' : "") + ">" + t[1] + "</a>"; }).join("") + "</nav>" + ADMIN[tab]();
}
