// Runs the view's own code for what the page asks of a reason, and for how it reads the
// view's answer to a DECISION, for tests/test_view_page_decides.py.
//
//   node view_decides.mjs < {"reasons": [text, ...], "answers": [[status, body], ...]}
//     prints what each reason lacks, and what the page says of each answer
import { readFileSync } from "node:fs";
import { heard, lacks } from "../src/agloe/view/static/state.js";

const asked = JSON.parse(readFileSync(0, "utf8"));
const found = { lacks: asked.reasons.map(lacks), heard: asked.answers.map(([status, body]) => heard(status, body)) };
process.stdout.write(JSON.stringify(found));
