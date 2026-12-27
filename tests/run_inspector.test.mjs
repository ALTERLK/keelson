// node --experimental-default-type=module --test tests/run_inspector.test.mjs
// Use the shipped recordings. A new trace format should fail here, not silently
// attach old captions or a success indicator to a different outcome.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { featured, inspectTrace } from "../keelson/web/static/js/runData.js";

function trace(example) {
  const src = new URL(`../demo/traces/${example.id}.jsonl`, import.meta.url);
  const [header, ...events] = readFileSync(src, "utf8").trim().split(/\r?\n/).map((line) => JSON.parse(line));
  assert.equal(header.type, "trace_header");
  return { meta: header.data, events };
}

const [repair, rollback, gate] = featured;

test("page examples use literal test inputs, including a list shorter than one page", () => {
  const original = trace(repair);
  const { examples } = inspectTrace(repair, original);
  assert.deepEqual(examples.map((x) => [x.items.length, x.size, x.complete, x.pages.length]),
    [[5, 2, 2, 3], [4, 2, 2, 2], [1, 5, 0, 1]]);
  assert.deepEqual(examples[0].pages, [[1, 2], [3, 4], [5]]);
  const tests = original.events.find((e) => e.data.preview?.includes("def test_partial_last_page"));
  tests.data.preview = tests.data.preview.replace("[3, 4], [5]", "[3, 4], [9]");
  assert.deepEqual(inspectTrace(repair, original).examples.map((x) => x.items.length), [4, 1]);
});
for (const example of featured) {
  test(`${example.key} uses four original, ordered events and the actual recording length`, () => {
    const original = trace(example);
    const run = inspectTrace(example, original);
    assert.equal(run.stops.length, 4);
    assert.ok(run.stops.every((e, i) => original.events.includes(e) && (!i || run.stops[i - 1].t <= e.t)));
    assert.equal(run.duration, original.events.at(-1).t);
    assert.equal(run.tools, original.events.filter((e) => e.type === "tool_call").length);
    original.events = original.events.filter((e) => e !== run.stops.at(-1));
    assert.throws(() => inspectTrace(example, original));
  });
}

test("the targeted and independent pytest runs do not share a result", () => {
  const original = trace(repair);
  const verified = original.events.find((e) => e.type === "verify" && e.data.phase === "done").data;
  verified.runs[0].summary = "4 passed in 1.23s";
  const run = inspectTrace(repair, original);
  assert.equal(run.verified.summary, "4 passed in 1.23s");
  assert.match(run.targeted.command, /test_pager\.py/);
  assert.doesNotMatch(run.targeted.summary, /1\.23s/);
  assert.deepEqual(run.diff.filter((l) => l.kind).map((l) => l.kind), ["del", "add"]);
  assert.ok(run.names.includes("test_partial_last_page"));
  verified.status = "failed";
  assert.throws(() => inspectTrace(repair, original));
});

test("undo keeps the failed Git check and distinguishes restored and removed files", () => {
  const original = trace(rollback);
  const run = inspectTrace(rollback, original);
  assert.match(run.error, /not a git repository/);
  assert.deepEqual(run.restored, ["stats.py"]);
  assert.equal(run.removed.length, 2);
  run.stops.at(-1).data.conflicts.push("stats.py");
  assert.throws(() => inspectTrace(rollback, original));
});

test("an approval cannot be presented as a denied installation", () => {
  const original = trace(gate);
  const run = inspectTrace(gate, original);
  assert.equal(run.stops[2].data.request_id, run.stops[3].data.request_id);
  assert.match(run.command, /pip install numpy/);
  run.stops[3].data.allowed = true;
  assert.throws(() => inspectTrace(gate, original));
});
