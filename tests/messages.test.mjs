// node --experimental-default-type=module --test tests/messages.test.mjs
// The shipped sessions were recorded in Chinese. Everything Keelson itself says
// in them must be readable in the English console, and must match the events.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { setLang } from "../keelson/web/static/js/i18n.js";
import { undoDetail, verifyDetail } from "../keelson/web/static/js/messages.js";
import { answerOf, reasonOf, requestOf } from "../keelson/web/static/js/recordings.js";
import { apply, initialState } from "../keelson/web/static/js/store.js";

globalThis.document = { documentElement: {}, querySelectorAll: () => [] };   // what setLang() touches

function events(id) {
  const src = new URL(`../demo/traces/${id}.jsonl`, import.meta.url);
  return readFileSync(src, "utf8").trim().split(/\r?\n/).slice(1).map((line) => JSON.parse(line)).map((e) => ({ ...e, time: e.t }));
}
const replay = (list) => list.reduce(apply, initialState());
const itemOf = (state, kind) => state.items.find((item) => item.kind === kind);

test("the verification line names the check, its result, who ran it and when", () => {
  setLang("en");
  assert.equal(verifyDetail(replay(events("04-undo-shell")).lastVerify), "python -m pytest -q: 2 passed in 0.02s (run by Keelson at 15:12)");
  assert.match(verifyDetail(replay(events("02-permission-gate")).lastVerify), /^This project has no check command/);
  assert.equal(verifyDetail(replay(events("03-skill-evolution")).lastVerify), "Only documentation changed.");
  setLang("zh");
  assert.equal(verifyDetail(replay(events("04-undo-shell")).lastVerify), "python -m pytest -q: 2 passed in 0.02s（Keelson 于 15:12 运行）");
});

test("a check the agent ran itself is not credited to Keelson", () => {
  setLang("en");
  const run = { command: "npm test", exit_code: 0, summary: "3 passing", at: "09:30" };
  const step = (type, data) => ({ type, data, time: 0 });
  const done = step("verify", { phase: "done", status: "passed", runs: [run] });
  // Keelson's first run failed; the agent then fixed the code and ran the check again.
  const state = replay([step("verify", { phase: "running", commands: ["npm test"] }), step("tool_call", { name: "run_shell" }), done]);
  assert.equal(verifyDetail(state.lastVerify), "npm test: 3 passing (run by the agent at 09:30)");
});

test("an undo separates restored files from removed ones, and a refused one gives its reason", () => {
  setLang("en");
  const undo = itemOf(replay(events("04-undo-shell")), "undo");
  assert.deepEqual([undo.restored, undo.removed], [["stats.py"], ["build/report.txt", "stats_backup.py"]]);
  assert.equal(undoDetail(undo), "1 file restored, 2 new files removed. /redo reverses this.");
  assert.equal(undoDetail({ ...undo, ok: false, message: "Nothing to undo." }), "Nothing to undo.");
  assert.match(undoDetail({ ...undo, ok: false, conflicts: ["stats.py"] }), /nothing was undone/);
});

test("every Chinese request and answer has an English text", () => {
  setLang("en");
  const chinese = (text) => /[\u4e00-\u9fff]/.test(text);
  for (const id of ["01-fix-failing-test", "02-permission-gate", "03-skill-evolution", "04-undo-shell", "05-ask-irreversible"]) {
    const { items } = replay(events(id));
    for (const [kind, english] of [["user", requestOf], ["assistant", answerOf]]) {
      items.filter((item) => item.kind === kind).forEach((item, n) => {
        assert.equal(Boolean(english(id, n)), chinese(item.text), `${id}, ${kind} ${n}`);
        assert.ok(!chinese(english(id, n) ?? ""));
      });
    }
  }
});

test("the permission reason follows the interface language", () => {
  const request = events("05-ask-irreversible").find((e) => e.type === "confirm_request").data;
  setLang("en");
  assert.match(reasonOf("05-ask-irreversible", request), /^`python -m pip install numpy` installs/);
  assert.equal(reasonOf("another-session", request), request.reason);
  setLang("zh");
  assert.equal(reasonOf("05-ask-irreversible", request), request.reason);
});
