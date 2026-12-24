const fs = require("fs"), R = require("../web/reader.js");
const [cin, cout] = process.argv.slice(2);
fs.writeFileSync(cout, JSON.stringify(JSON.parse(fs.readFileSync(cin, "utf8")).map((a) => { try { return R.read(...a); } catch (e) { return { error: e.message }; } })));
