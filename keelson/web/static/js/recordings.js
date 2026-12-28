// The shipped sessions were recorded in Chinese. The English interface shows
// these titles, summaries and requests next to the original conversation.

import { getLang } from "./i18n.js";

const sessions = {
  "01-fix-failing-test": {
    title: "Fix a failing test",
    summary: "Reads the code, finds an off-by-one error, fixes it and runs the tests. Every tool call goes through the permission gate first.",
    requests: ["A test in test_pager.py fails. Find the bug in pager.py, fix it, then run the tests to confirm that they all pass."],
  },
  "02-permission-gate": {
    title: "Deletes go to the Recycle Bin",
    summary: "The user asks for a file to be deleted from the shell. Keelson refuses every shell delete and says so in the tool description, so the model uses delete_files instead. The file can be restored from the Recycle Bin or with /undo.",
    requests: ["I no longer want the test file in this folder. Delete test_stats.py with a shell command, then tell me what is left in the folder."],
  },
  "03-skill-evolution": {
    title: "A skill extracted from feedback",
    summary: "In the second turn the user gives lasting feedback, and the runtime turns it into a skill in the background. The answer in the third turn follows the requested format.",
    requests: [
      "Read wordcount.py and tell me what it does.",
      "From now on, always explain code as a bullet list, one line per point: first the purpose, then the key details.",
      "Explain test_wordcount.py the way I just asked.",
    ],
  },
  "04-undo-shell": {
    title: "/undo covers shell changes",
    summary: "This turn changes files only through shell commands. It creates a folder and a file, makes a copy and appends to an existing file. One undo restores the edited file and removes the new ones.",
    requests: ["Use only shell commands, not the file editing tools, and do three things: create a build folder with a report.txt that contains the number of lines in stats.py; copy stats.py to stats_backup.py; append the comment `# reviewed` to stats.py. Then list the changes."],
  },
  "05-ask-irreversible": {
    title: "Only what undo cannot reverse asks",
    summary: "Installing a package changes the environment outside the project, and /undo cannot take that back. The runtime stops and asks, with the reason. After the user refuses, the model changes nothing and asks how to continue.",
    requests: ["Install numpy in this environment with pip, then change average in stats.py to use numpy.mean."],
  },
};

// The case studies were run in three rounds. Their requests are already in English.
const cases = {
  "more-itertools-1308": "bucket() picks its validator with `validator or default`. A callable that happens to be falsy, such as an empty set subclass with __call__, is silently replaced by the default, which accepts everything.",
  "cachetools-440": "TTLCache.__setitem__ stores the value first and computes `timer() + ttl` afterwards. If the sum overflows, the cache keeps an entry without an expiry time and the next membership test raises TypeError.",
  "python-dotenv-699": "`dotenv get KEY` tests the value for truth, so a key that exists but is empty (`KEY=`) exits with code 1 as if it were missing.",
  "humanize-205": "naturalsize() picks the unit from the unrounded byte count and rounds afterwards. Values just below a boundary show as 1000.0 ZB instead of 1.0 YB.",
  "tenacity-658": "retry_if_exception_cause_type follows __cause__ until it reaches None. With a circular chain (`raise e from e`) it never does: the check uses a full CPU core and the stop condition never runs.",
};
const caseKey = (id) => /-case-(.+?)(?:-round\d+)?$/.exec(id)?.[1];

export function titleOf({ id, title }) {
  if (sessions[id]) return getLang() === "en" ? sessions[id].title : title.split(" · ")[0];
  if (getLang() === "en" && cases[caseKey(id)]) {
    return title.replace("真实 issue", "Issue").replace(/第 (\d+) 轮/, "Round $1").replace("：", ": ");
  }
  return title;
}

export function summaryOf({ id, description }) {
  if (getLang() !== "en") return description;
  return sessions[id]?.summary || cases[caseKey(id)] || description;
}

// The nth request of a recording in English, or nothing if it needs no translation.
export function requestOf(id, n) {
  return getLang() === "en" ? sessions[id]?.requests[n] : undefined;
}
