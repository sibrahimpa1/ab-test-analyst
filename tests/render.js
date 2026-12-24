/* Runs the built page's own scripts against a minimal document and opens every route it is given.
   Prints {route: html}; a route that throws fails the run. */
const fs = require("fs"), vm = require("vm");
const [file, ...routes] = process.argv.slice(2);
const html = fs.readFileSync(file, "utf8");
const els = {}, on = {};
const el = () => ({ innerHTML: "", textContent: "", dataset: {}, style: {}, value: "", hidden: false, classList: { add() {}, remove() {}, toggle() {} },
  setAttribute() {}, removeAttribute() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], focus() {}, closest: () => null });
const document = { querySelector: (s) => (els[s] = els[s] || el()), querySelectorAll: () => [], getElementById: (i) => (els["#" + i] = els["#" + i] || el()),
  addEventListener() {}, createElement: el, activeElement: null, body: el(), documentElement: el(), title: "" };
const location = { hash: "" };
const win = { document, location, addEventListener: (t, f) => ((on[t] = on[t] || []).push(f)), scrollTo() {}, setTimeout: () => 0, clearTimeout() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }), requestAnimationFrame() {}, innerWidth: 1400, console, history: { replaceState(_, __, u) { location.hash = u; } } };
win.window = win;
vm.createContext(win);
for (const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(m[1], win);
const out = {};
for (const r of routes) {
  location.hash = r;
  on.hashchange.forEach((f) => f());
  out[r] = els["#view"].innerHTML;
}
process.stdout.write(JSON.stringify(out));
