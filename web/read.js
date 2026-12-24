/* Read a test: a CSV with a row per day and variant in, the desk's verdict out. The demo reads it in this
   page (web/reader.js); on a service the service reads it, by the same rules. Nothing is kept. */
var R = { name: "", text: "", control: null, mde: 8, split: "", out: null, error: "", run: 0 };
function readFile(f) {
  if (!f) return;
  if (f.size > 2e5) return readText(f.name, "x".repeat(50001)); // refused by the reader, in its own words
  f.text().then(function (t) { readText(f.name, t); }, function () { toast("That file can\u2019t be opened."); });
}
function readText(name, text) {
  Object.assign(R, { name: name, text: text, control: null, split: "", out: null, error: "" });
  delete S.stop.read; readAgain();
}
function readAgain(focus) {
  var run = ++R.run, split = R.split.trim() ? R.split.split(/[/:, ]+/).filter(Boolean).map(Number) : null, share = R.mde / 100;
  function done(out, error) {
    if (run !== R.run) return; // a later change is already being read
    if (out) R.out = out;
    R.error = error || "";
    if (S.view === "read") render(focus);
  }
  if (!D.live) { try { done(LiftReader.read(R.text, R.control, share, split)); } catch (e) { done(null, e.message); } return; }
  if (split && split.some(isNaN)) return done(null, "Write the planned split as numbers, such as 50/50.");
  api("POST", "/api/read", { csv: R.text, control: R.control, mde: share, split: split }).then(done, function (e) { if (e.code === 401) signOut(); else done(null, e.message); });
}
var OWN = {
  srm: function (a, c) { return c.detail.counts.map(int).join(" vs ") + " users against a planned " + c.detail.expected.map(int).join(" vs ") + "."; },
  power: function (a, c) { return int(a.have) + " users per variant of the " + int(a.need) + " needed to see a " + R.mde + "% lift (" + Math.round(c.detail.power * 100) + "% power). At least 7 days."; },
  multiple: function (a) { return a.comparisons.length > 1 ? "p-values adjusted with Holm, so a lucky one can\u2019t pass as a win." : "One comparison, nothing to adjust."; },
  peeking: function (a, c) { return "A test that allows reading it every day gives p " + pv(c.detail.seq_p) + "."; },
  novelty: function (a) { return "First week " + pct(a.novelty.early) + ", after it " + pct(a.novelty.late) + " (" + pct2(a.novelty.late_ci) + ")."; },
  mix: function (a) { return a.mix.moved ? "Totals say " + pct(a.mix.pooled.rel) + ", the same days compared say " + pct(a.mix.same.rel) + ". Days are compared like for like." : "Totals and day-by-day comparison agree."; }
};
function ownItem() {
  var a = R.out;
  a.checks.forEach(function (c) { c.text = OWN[c.id](a, c); });
  return { e: { id: "read", name: R.name, variants: a.variants }, a: a, daily: a.daily, checks: [], decision: null, exp: null };
}
function summary() {
  var a = R.out, b = a.best;
  return vname(a.verdict) + ": " + b.variant + " against " + a.variants[0] + "\n" + pct(b.res.rel) + " conversion (95% interval " + pct2(b.res.rel_ci) + "), adjusted p " + pv(b.p_adj).replace("\u2009", " ") + "\n" +
    int(a.have) + " of " + int(a.need) + " users per variant, " + plural(a.days, "day") + "\n" + a.why;
}
function sampleButtons() { return '<div class="btns">' + D.examples.map(function (x, i) { return '<button class="btn sm" id="sample-' + i + '" data-act="sample" data-i="' + i + '">' + ico("file-text") + esc(x.name) + "</button>"; }).join("") + "</div>"; }
function pickFile(text, kind) { return '<label class="btn ' + kind + '">' + ico("upload") + text + '<input class="vh" id="file" type="file" accept=".csv,.tsv,.txt,text/csv" data-in="file"></label>'; }
function viewRead() {
  if (!R.out) return pageHead("Read a test", "") + '<section class="card drop"><span class="mark">' + ico("upload") + '</span><h2>Drop a CSV here</h2><p class="muted">One row per day and variant</p>' +
    (R.error ? '<p class="alert" role="alert">' + ico("triangle-alert") + "<span>" + (R.name ? "<b>" + esc(R.name) + "</b> " : "") + esc(R.error) + "</span></p>" : "") + pickFile("Choose a file", "primary") +
    '<pre class="csv" tabindex="0" aria-label="The columns it needs">date,variant,users,conversions\n2026-12-01,Control,3180,102\n2026-12-01,New page,3204,118</pre></section>' +
    '<div class="grid g2"><section class="card stack"><div class="card-head" style="margin:0">' + chip("flask-conical", "Try one") + "</div>" + sampleButtons() + "</section>" +
    '<section class="card"><form data-form="paste" class="stack"><label for="paste"><span class="chip"><span class="ico">' + ico("scroll-text") + '</span>Paste rows</span></label><textarea id="paste" class="field mono" name="csv" rows="4" required spellcheck="false"></textarea><button class="btn">Read</button></form></section></div>';
  var it = ownItem(), a = it.a, b = a.best, r = b.res, ok = a.checks.filter(function (c) { return c.ok; }).length, days = a.daily;
  var h = '<header class="head"><a class="back" href="#tests" aria-label="All tests">' + ico("arrow-left") + '</a><div class="grow"><h1>' + esc(R.name) + "</h1><p>" + dshort(days[0].date) + " to " + dshort(days[days.length - 1].date) + ", " + plural(a.days, "day") + '</p></div><div class="btns"><button class="btn" data-act="copy">' + ico("file-text") + "Copy result</button>" + pickFile("Another file", "") + "</div></header>";
  h += '<div class="exp"><section class="card a-res"><div class="read"><div>' + chart(gauge({ v: r.rel, lo: r.rel_ci[0], hi: r.rel_ci[1], tone: toneOf(a.verdict) })) + '</div><div class="memo"><div class="tags">' + badge(b.variant, "line") + badge("against " + a.variants[0], "line") + "</div><h2>" + esc(a.why) + "</h2></div></div>" +
    '<dl class="wells"><div class="well"><dt>' + esc(a.variants[0]) + "</dt><dd>" + rate(r.control) + '</dd></div><div class="well"><dt>' + esc(b.variant) + "</dt><dd>" + rate(r.treatment) + '</dd></div><div class="well"><dt>' + (a.comparisons.length > 1 ? "Adjusted p" : "p") + "</dt><dd>" + pv(b.p_adj) + '</dd></div><div class="well"><dt>Users per variant</dt><dd>' + int(a.have) + ' <span class="muted small">of ' + int(a.need) + "</span>" + meter(a.have / a.need) + "</dd></div></dl></section>";
  h += '<section class="card hero dec a-dec" aria-label="Verdict"><div class="btns">' + badge(a.verdict === "keep_running" ? "About " + plural(a.more_days, "more day") : ok + " of " + a.checks.length + " checks pass", "", MARK[a.verdict]) + '</div><h2 style="font-size:26px">' + esc(vname(a.verdict)) + "</h2>" +
    '<form class="stack" data-form="options"><div class="f"><label for="r-control">Control</label><select id="r-control" class="field" data-read="control">' + a.variants.slice().sort().map(function (v) { return '<option value="' + esc(v) + '"' + (v === a.variants[0] ? " selected" : "") + ">" + esc(v) + "</option>"; }).join("") + "</select></div>" +
    '<div class="f"><label for="r-mde">Smallest lift worth finding, %</label><input id="r-mde" class="field" type="number" min="0.5" max="100" step="any" value="' + esc(R.mde) + '" data-read="mde"></div>' +
    '<div class="f"><label for="r-split">Planned split, ' + a.variants.map(esc).join(" / ") + '</label><input id="r-split" class="field" value="' + esc(R.split) + '" placeholder="' + (a.variants.length === 2 ? "50/50" : a.variants.map(function () { return 1; }).join("/")) + '" autocomplete="off" data-read="split"></div>' +
    (R.error ? '<p class="alert" role="alert">' + ico("triangle-alert") + "<span>" + esc(R.error) + "</span></p>" : "") + "</form></section>";
  h += '<div class="stack a-main">' + secLift(it) + secCompare(it) + (a.days > 1 && a.variants.length === 2 ? secDaily(it) : "") + "</div>";
  h += '<section class="card flush checks a-side"><div class="card-head">' + chip("shield-check", "Checks") + '<span class="muted small">' + ok + " of " + a.checks.length + "</span></div>" + a.checks.map(function (c) {
    var k = CHECK[c.id];
    return '<details class="' + (c.ok ? "" : "fail") + '"><summary>' + tile(c.ok ? "check" : "x", c.ok ? "good" : "bad") + '<span class="nm">' + k[0] + '<span class="vh">' + (c.ok ? ", passes" : ", fails") + '</span></span><span class="vl num">' + esc(k[1](a, c)) + "</span></summary><p>" + esc(c.text) + "</p></details>";
  }).join("") + "</section></div>";
  return h;
}
