// An editorial, four-stop view of each shipped example. Read the timings,
// code and outcomes from the same trace as the console. Never infer a pass
// from a missing event, or show a stale explanation after a re-recording.
export const featured = [
  { id: "01-fix-failing-test", key: "repair", inspect: repair },
  { id: "04-undo-shell", key: "rollback", inspect: rollback },
  { id: "05-ask-irreversible", key: "gate", inspect: gate },
];

function required(value) {
  if (!value) throw new Error("Recording does not match this walkthrough");
  return value;
}

function readLines(event) {
  const lines = event.data.preview.trimEnd().split("\n").map((line) => {
    const [, n, code] = required(line.match(/^\s*(\d+) \| ?(.*)$/));
    return { n, code };
  });
  if (lines.at(-1)?.code === "") lines.pop();
  return lines;
}

function suite(result) {
  required(result.data.status === "passed");
  const run = required(result.data.runs.find((r) => r.command.includes("pytest") && r.exit_code === 0));
  const [, count] = required(run.summary.match(/^(\d+) passed/));
  return { ...run, count: Number(count) };
}

export function inspectTrace(example, { meta, events }) {
  required(meta?.scripted === false && events?.length && events.every((e) => Number.isFinite(e.t)));
  const calls = events.filter((e) => e.type === "tool_call");
  function find(type, match) {
    return required(events.find((e) => e.type === type && match(e.data)));
  }
  function tool(name, match) {
    const call = find("tool_call", (d) => d.name === name && match(d.input));
    const result = find("tool_result", (d) => d.id === call.data.id);
    return { call, result };
  }
  const verify = () => find("verify", (d) => d.phase === "done");
  const info = example.inspect({ find, tool, verify });
  required(info.stops.every((e, i, arr) => i === 0 || e.t >= arr[i - 1].t));
  return { ...info, meta, events, tools: calls.length, duration: events.at(-1).t };
}

// Read the literal examples only. Never evaluate a Python expression from a trace.
function pageExamples(lines, oldLine) {
  if (oldLine?.trim() !== "n = len(items) // page_size") return [];
  return lines.flatMap(({ code }) => {
    const match = code.trim().match(/^assert paginate\((\[[0-9, ]+\]), ([1-9]\d*)\) == (\[[0-9, \[\]]+\])$/);
    if (!match) return [];
    try {
      const items = JSON.parse(match[1]), size = Number(match[2]), expected = JSON.parse(match[3]);
      if (!items.length || items.length > 6 || !Number.isSafeInteger(size) || size > 10 ||
          !items.every((n) => Number.isInteger(n) && n >= 0 && n < 10)) return [];
      const pages = Array.from({ length: Math.ceil(items.length / size) }, (_, i) =>
        items.slice(i * size, (i + 1) * size));
      if (JSON.stringify(pages) !== JSON.stringify(expected)) return [];
      return [{ size, items, pages, complete: Math.floor(items.length / size) }];
    } catch {
      return [];
    }
  }).sort((a, b) => b.items.length - a.items.length);
}

function repair({ tool, verify }) {
  const source = tool("read_file", (q) => q.file_path === "pager.py").result;
  const tests = tool("read_file", (q) => q.file_path === "test_pager.py").result;
  const edit = tool("edit_file", (q) => q.file_path === "pager.py").result;
  const run = tool("run_shell", (q) => q.command.includes("pytest test_pager.py"));
  const check = verify();
  const verified = suite(check);
  required(check.data.changed.length === 1 && check.data.changed[0] === "pager.py");
  required(source.data.ok && tests.data.ok && edit.data.ok && run.result.data.ok);
  const testLines = readLines(tests);
  const names = testLines.filter((l) => l.code.startsWith("def test_")).map((l) => l.code.slice(4).split("(")[0]);
  const target = testLines.findIndex((l) => l.code.includes("def test_partial_last_page("));
  const result = run.result.data.preview.trim().split("\n").at(-1);
  required(target > 0 && names.length === verified.count && result.startsWith(`${verified.count} passed`));

  // Show the logic change in context, leaving the comment-only edit in the log.
  const lines = readLines(source);
  const delta = edit.data.preview.split("\n");
  const added = required(delta.find((line) => /^\+\s+n = /.test(line)));
  const doc = required(delta.find((line) => /^\+\s+"""/.test(line)));
  const logic = (s) => s.split("#")[0].trimEnd();
  const diff = lines.flatMap(({ n, code }) => {
    if (code.trimStart().startsWith('"""')) return { n, code: doc.slice(1) };
    if (!code.trimStart().startsWith("n = ")) return { n, code };
    required(delta.includes("-" + code) && added.includes("-(-len(items) // page_size)"));
    return [{ n: "−", code: logic(code), kind: "del" }, { n: "+", code: logic(added.slice(1)), kind: "add" }];
  });
  required(diff.some((line) => line.kind === "add"));
  return {
    stops: [tests, edit, run.result, check], names, diff, verified,
    examples: pageExamples(testLines, diff.find((line) => line.kind === "del")?.code),
    tests: testLines.slice(Math.max(0, target - 3), target + 2),
    targeted: { command: run.call.data.input.command, summary: result },
  };
}

function rollback({ find, tool, verify }) {
  const change = tool("run_shell", (q) => q.command.includes("stats_backup.py")).result;
  const git = tool("run_shell", (q) => q.command.includes("git status"));
  const check = verify();
  const undo = find("undo", (d) => d.verb === "undo");
  const { restored, removed, conflicts } = undo.data;
  required(change.data.ok && !git.result.data.ok && git.result.data.preview.includes("not a git repository"));
  required(undo.data.ok && restored.length === 1 && restored[0] === "stats.py" &&
    removed.length === 2 && removed.includes("build/report.txt") && removed.includes("stats_backup.py") &&
    conflicts.length === 0 && check.data.changed.length === 3);
  return {
    stops: [change, git.result, check, undo], restored, removed, verified: suite(check),
    command: git.call.data.input.command, error: git.result.data.preview.split("\n").slice(0, 2).join("\n"),
  };
}

function gate({ find, tool }) {
  const read = tool("read_file", (q) => q.file_path === "stats.py").result;
  const shell = find("tool_call", (d) => d.name === "run_shell" && d.input.command.includes("pip install numpy"));
  const request = find("confirm_request", (d) => d.message === shell.data.input.command);
  const answer = find("confirm_resolved", (d) => d.request_id === request.data.request_id);
  required(read.data.ok && answer.data.choice === "deny" && answer.data.allowed === false);
  find("permission", (d) => d.id === shell.data.id && d.action === "deny");
  return {
    stops: [read, shell, request, answer], source: readLines(read),
    command: shell.data.input.command, tool: shell.data.name,
  };
}
