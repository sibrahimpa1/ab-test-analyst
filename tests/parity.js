const fs = require("fs");
const P = require("../web/planner.js"), E = require("../web/engine.js");
const [cin, cout] = process.argv.slice(2);
const c = JSON.parse(fs.readFileSync(cin, "utf8"));
fs.writeFileSync(cout, JSON.stringify({
  planner: c.planner.map((x) => [P.sampleSize(x[0], x[1], x[2], x[3]), P.powerAt(x[0], x[1], x[4], x[2]), P.zFor(x[5]), P.phi(x[6])]),
  designs: c.designs.map((x) => E.design(...x)),
  programs: c.programs.map((x) => E.program(...x)),
  plans: c.plans.map((x) => { const auto = E.autoplan(x, c.traffic, c.freezes, c.today);
    return { before: E.conflicts(x, c.traffic, c.freezes, c.today, c.wary), after: E.conflicts(auto, c.traffic, c.freezes, c.today, c.wary), starts: auto.map((t) => t.start), days: x.map((t) => E.length(t, c.traffic)) }; }),
}));
