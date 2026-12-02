const fs = require("fs");
const P = require("../web/planner.js");
const [cin, cout] = process.argv.slice(2);
const cases = JSON.parse(fs.readFileSync(cin, "utf8"));
fs.writeFileSync(cout, JSON.stringify(cases.map((c) => [P.sampleSize(c[0], c[1], c[2], c[3]), P.powerAt(c[0], c[1], c[4], c[2]), P.zFor(c[5]), P.phi(c[6])])));
