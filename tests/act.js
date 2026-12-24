/* node act.js <page.html>, with {steps, answers} on standard input (too long for an argument on Linux): clicks through the built page without a browser: runs a script of steps against a minimal document
   and prints what the page's own data says afterwards. Steps: ["go", hash], ["click", act, dataset],
   ["user", id], ["submit", kind, id, values], ["type", dataset, value], ["later"].
   answers: what the service says to each "METHOD path", one after the other; the last one repeats. */
const fs = require("fs"), vm = require("vm");
const file = process.argv[2], { steps, answers } = JSON.parse(fs.readFileSync(0, "utf8"));
const html = fs.readFileSync(file, "utf8");
const els = {}, on = {}, doc = {}, timers = [];
const el = (d) => ({ innerHTML: "", textContent: "", dataset: d || {}, style: {}, value: "", hidden: false, offsetWidth: 0, offsetHeight: 0, classList: { add() {}, remove() {}, toggle() {} },
  setAttribute() {}, removeAttribute() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], focus() {}, closest() { return this; }, checkValidity: () => true });
const document = { querySelector: (s) => (els[s] = els[s] || el()), querySelectorAll: () => [], getElementById: (i) => (els["#" + i] = els["#" + i] || el()),
  addEventListener: (t, f) => ((doc[t] = doc[t] || []).push(f)), createElement: el, activeElement: null, body: el(), documentElement: el(), title: "" };
const location = { hash: "" };
const win = { document, location, addEventListener: (t, f) => ((on[t] = on[t] || []).push(f)), scrollTo() {}, setTimeout: (f, ms) => timers.push([f, ms]), clearTimeout: (i) => { if (timers[i - 1]) timers[i - 1][0] = null; },
  matchMedia: () => ({ matches: false, addEventListener() {} }), innerWidth: 1400, console };
const say = answers, asked = [];
win.fetch = (path, o) => {
  const key = o.method + " " + path, list = say[key], a = list && (list.length > 1 ? list.shift() : list[0]);
  asked.push([key, o.headers.Authorization || o.headers["X-User"] || "", o.body || ""]);
  if (!a) return Promise.reject(new Error("offline"));
  return Promise.resolve({ ok: a.status < 400, status: a.status, json: () => Promise.resolve(JSON.parse(JSON.stringify(a.body))) });
};
win.sessionStorage = { v: "a-token", getItem() { return this.v; }, setItem(k, v) { this.v = v; }, removeItem() { this.v = null; } };
win.window = win;
vm.createContext(win);
for (const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(m[1], win);
const fire = (type, target) => doc[type].forEach((f) => f({ target, type, preventDefault() {}, button: 0 }));
const view = () => els["#view"].innerHTML;
const DO = {
  go: (h) => { location.hash = h; on.hashchange.forEach((f) => f()); },
  click: (act, d) => fire("click", el(Object.assign({ act }, d))),
  user: (id) => fire("change", Object.assign(el({ in: "user" }), { value: id })),
  type: (d, value) => fire("input", Object.assign(el(d), { value, form: { elements: {} } })),
  submit: (kind, id, values) => fire("submit", Object.assign(el({ form: kind, id }), { elements: Object.fromEntries(Object.entries(values || {}).map(([k, v]) => [k, { value: v }])) })),
  later: () => { const run = timers.splice(0, timers.length); run.forEach(([f]) => f && f()); },
};
(async () => {
  const seen = [], settle = async () => { for (let i = 0; i < 60; i++) await null; };
  await settle();
  for (const [name, ...args] of steps) { DO[name](...args); await settle(); seen.push(view()); }
  const D = win.LIFT || { items: [], alerts: [] };
  process.stdout.write(JSON.stringify({ views: seen, asked, items: Object.fromEntries(D.items.map((i) => [i.e.id, { decision: i.decision && i.decision.status, exp: i.exp && i.exp.status, checks: i.a.checks.map((c) => [c.id, c.ok]) }])), alerts: D.alerts, toast: (els["#toast"] || el()).innerHTML }));
})();
