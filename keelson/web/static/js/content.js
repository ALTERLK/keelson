// Long-form explanatory text, in both languages: the overview page, the
// concept pop-overs and the guided-tour captions. Kept apart from i18n.js
// (short interface labels) because this is prose, edited as prose.
// Overview texts may contain `code spans`.

import { getLang } from "./i18n.js";

export function pick(entry) {
  if (entry === null || entry === undefined) return "";
  if (typeof entry === "string") return entry;
  return entry[getLang()] ?? entry.en ?? "";
}

// ─── Overview page ──────────────────────────────────────────

export const intro = {
  en: "Keelson is a coding agent with a Windows desktop app and a command line for Windows, Linux and macOS.",
  zh: "Keelson 是一个编码助手，有 Windows 桌面版，也有能在 Windows、Linux 和 macOS 上使用的命令行版。",
};

export const features = [
  {
    name: { en: "Undo", zh: "撤销" },
    what: {
      en: "Restores the project files a turn changed, including files that shell commands created, changed or deleted. Files ignored by `.gitignore` are not covered.",
      zh: "还原一轮对项目文件的改动，包括 shell 命令新建、修改和删除的文件。`.gitignore` 忽略的文件不在其中。",
    },
    how: {
      en: "Console: Review, then Undo, or Put back for one file. Terminal: `/undo`, `/rewind N`, `/revert FILE`.",
      zh: "控制台：审阅 → 撤销，或对单个文件点“还原”。终端：`/undo`、`/rewind N`、`/revert 文件`。",
    },
  },
  {
    name: { en: "Verification", zh: "完工验证" },
    what: {
      en: "After a turn that changed code, Keelson runs the project's checks itself and marks the answer as verified, checks fail or not verified. A claim that tests pass is flagged when no passing run backs it.",
      zh: "改过代码的一轮结束后，Keelson 自己运行项目的检查，并在回答上标出：已验证、未通过或未验证。模型说“测试通过”却没有对应的成功记录时，会被标出来。",
    },
    how: {
      en: "Automatic. The commands are in the Verify section of `KEELSON.md`; `/verify init` writes it.",
      zh: "自动进行。检查命令写在 `KEELSON.md` 的 Verify 一节，也可以用 `/verify init` 生成。",
    },
  },
  {
    name: { en: "Deletes", zh: "删除" },
    what: {
      en: "Deleting from the shell is refused; the agent's `delete_files` tool moves files to the Recycle Bin. Deleting the home folder or a drive root and erasing a disk are refused in every mode.",
      zh: "shell 里的删除命令一律拒绝，Agent 只能用 `delete_files` 把文件移到回收站。删主目录、删盘符根目录和擦盘在任何模式下都拒绝。",
    },
    how: { en: "Automatic. `/undo` or the Recycle Bin brings a file back.", zh: "自动进行。用 `/undo` 或回收站找回文件。" },
  },
  {
    name: { en: "Scope", zh: "范围" },
    what: {
      en: "The files you @-mention and the files the model declares are the scope of a request. Before changing any other file the agent has to ask.",
      zh: "你用 @ 提到的文件和模型声明的文件构成一次请求的范围。要改范围外的文件，Agent 必须先问你。",
    },
    how: { en: "Automatic. Review marks files outside the scope.", zh: "自动进行。审阅时会标出范围外的文件。" },
  },
  {
    name: { en: "Task ledger", zh: "任务账本" },
    what: {
      en: "Keeps the goal, your rules word for word, the plan and the changed files outside the conversation, so they survive a context fold and `--resume`.",
      zh: "把目标、你的规则原话、计划和改过的文件保存在对话之外，上下文折叠和 `--resume` 之后都还在。",
    },
    how: { en: "Console: the Task tab. Terminal: `/task`.", zh: "控制台：“任务”页。终端：`/task`。" },
  },
  {
    name: { en: "Permission modes", zh: "权限模式" },
    what: { en: "Set how much the agent may do without asking.", zh: "决定 Agent 不问你就能做多少事。" },
    how: {
      en: "Console: the Permissions menu. Terminal: Shift+Tab, or `--plan`, `--accept-edits`, `--dont-ask`, `--yolo`.",
      zh: "控制台：输入框下方的“权限模式”。终端：Shift+Tab，或 `--plan`、`--accept-edits`、`--dont-ask`、`--yolo`。",
    },
  },
  {
    name: { en: "Plan mode", zh: "计划模式" },
    what: { en: "The agent only reads and writes a plan. Nothing changes until you approve it.", zh: "Agent 只读取内容并写出计划，你批准之后才开始改动。" },
    how: {
      en: "Console: Plan in the Permissions menu. Terminal: Shift+Tab, or `keelson --plan \"...\"`.",
      zh: "控制台：在“权限模式”里选“计划”。终端：Shift+Tab，或 `keelson --plan \"...\"`。",
    },
  },
  {
    name: { en: "Skills", zh: "技能" },
    what: {
      en: "Lasting feedback becomes a skill that later tasks can use. A new version replaces the old one only if it does no worse on the skill's recorded examples.",
      zh: "长期有效的反馈会变成技能，供以后的任务使用。新版本在该技能的历史样本上不比旧版本差，才会替换旧版本。",
    },
    how: {
      en: "Say \"from now on, ...\". The Skill evolution page shows one change that was accepted and one that was blocked.",
      zh: "说一句“以后都……”。“技能进化”页面有一次被采纳和一次被拦下的改动。",
    },
  },
  {
    name: { en: "Sessions and replay", zh: "会话与回放" },
    what: { en: "Several conversations can run side by side. Every run is recorded and can be replayed step by step.", zh: "可以同时进行多个对话。每次运行都会录成事件日志，可以逐步回放。" },
    how: { en: "Console: the session list and the Traces page. Terminal: `keelson --resume`.", zh: "控制台：会话列表和“运行轨迹”页。终端：`keelson --resume`。" },
  },
  {
    name: { en: "Desktop app", zh: "桌面版" },
    what: { en: "The console in its own window, with a first-run wizard and a list of recent projects.", zh: "装在独立窗口里的控制台，带首次运行向导和最近项目列表。" },
    how: { en: "Windows: `Keelson.exe` in the release zip. From a checkout: `keelson desktop`.", zh: "Windows：发布压缩包里的 `Keelson.exe`。源码运行：`keelson desktop`。" },
  },
];

// The five stages of one turn through the loop.
export const stages = [
  {
    name: { en: "Model", zh: "模型" },
    what: {
      en: "The model reads the conversation, then answers or asks for a tool. Keelson speaks the OpenAI and the Anthropic protocol (DeepSeek is the default), keeps the prompt prefix stable so that the provider's cache hits, retries transient errors with backoff, and stops at a turn or cost limit.",
      zh: "模型读完对话后，要么直接回答，要么请求使用某个工具。Keelson 同时支持 OpenAI 和 Anthropic 两种协议（默认 DeepSeek），保持提示词前缀不变让服务商的缓存命中，对瞬时错误做退避重试，到达轮次或成本上限时停止。",
    },
    code: ["keelson/agent.py"],
  },
  {
    name: { en: "Permission gate", zh: "权限门" },
    what: {
      en: "Before a tool runs, the gate allows it, asks you or refuses it, depending on what `/undo` can reverse. Edits and ordinary commands inside the project run without asking. Installing packages, network access, `git push`, database, deploy and server commands and writing outside the project ask first and say why. Deleting the home folder or erasing a disk is refused in every mode.",
      zh: "工具执行之前，权限门按能不能撤销决定放行、询问还是拒绝。项目里的编辑和普通命令直接放行；装包、联网、`git push`、改数据库、部署、改服务器和写项目外的文件先问你，并写明原因；删主目录、擦盘在任何模式下都拒绝。",
    },
    code: ["keelson/tools.py", "keelson/safety.py", "keelson/effects.py"],
  },
  {
    name: { en: "Tool", zh: "工具执行" },
    what: {
      en: "The runtime reads the file or runs the command. The project was snapshotted in a separate Git repository when the turn began, so changes a command makes to project files can be undone. Commands print their output live and are killed with their whole process tree on timeout or Stop.",
      zh: "运行时读取文件或执行命令。这一轮开始时已经在独立的 Git 仓库里给项目拍了快照，所以命令对项目文件的改动可以撤销。命令边跑边显示输出；超时或点“停止”时，连同整个进程树一起结束。",
    },
    code: ["keelson/tools.py", "keelson/checkpoints.py"],
  },
  {
    name: { en: "Result", zh: "结果回写" },
    what: {
      en: "The tool's output goes back to the model, errors and refusals included, and the model decides the next step. If code changed and the checks fail at the end of the turn, their output goes back as well. The loop guard stops a tool that is called again and again with the same result.",
      zh: "工具的输出原样交还模型，包括报错和被拒绝，由模型决定下一步。如果代码改过而轮末的检查没有通过，检查的输出也会交还模型。同一个工具一再被调用而结果不再变化时，循环保护会叫停它。",
    },
    code: ["keelson/agent.py", "keelson/verify.py"],
  },
  {
    name: { en: "Fold", zh: "上下文折叠" },
    what: {
      en: "When the conversation gets too long for the model, older history is rewritten into structured notes so that the task can continue. The task ledger is not summarised: it goes back in word for word.",
      zh: "对话长到模型装不下时，较早的历史会改写成结构化笔记，让任务可以继续。任务账本不参与总结，按原文放回。",
    },
    code: ["keelson/agent.py", "keelson/ledger.py"],
  },
];

// ─── Concept pop-overs in the inspector ─────────────────────

export const help = {
  loop: {
    en: "One turn is a loop: the model asks for a tool, the gate checks it, the runtime runs it and the result goes back to the model, until the model answers. The highlighted dot is the current step.",
    zh: "一轮对话是一个循环：模型请求工具 → 权限门检查 → 运行时执行 → 结果回给模型，如此往复直到模型作答。亮起的圆点是当前正在进行的步骤。",
  },
  session: {
    en: "Tokens are the units a model reads and writes; the cost is estimated from them. The context window is how much the model can hold at once. When it fills up, older history is folded. Cache hits are input the provider has already seen; it bills them at a fraction of the price.",
    zh: "Token 是模型读写的计量单位，成本据此估算。上下文窗口是模型一次能装下的量，快满时较早的历史会被折叠。缓存命中是服务商已经见过的输入，只按一小部分价格计费。",
  },
  gate: {
    en: "Every tool call passes the permission gate first. Allowed: the gate saw nothing irreversible in it, so it ran without asking. Asked you: undo cannot reverse it, so it waited for your decision. Denied: it did not run, and the model was told why.",
    zh: "每次工具调用都先过权限门。放行：看不出有撤销不了的操作，没有问你就执行了。询问用户：撤销不了，停下来等你决定。拒绝：没有执行，并把原因告诉了模型。",
  },
  guards: {
    en: "Loop guard: how often a tool was stopped for repeating without new results. Context folds: how often history was condensed. Tool errors: calls that failed. The model sees each failure as it is.",
    zh: "循环保护：某个工具因反复调用且没有新结果而被叫停的次数。上下文折叠：历史被压缩的次数。工具报错：失败的调用数，这些失败会原样告诉模型。",
  },
  perf: {
    en: "Where this turn's time went. Model: waiting for the model's response. Tools: the runtime running them. Time spent waiting for your decision is listed separately.",
    zh: "这一轮的时间花在了哪里。模型：等模型回复。工具：运行时在执行。等你做决定的时间单独列出。",
  },
  verify: {
    en: "The badge shows the result of the project's checks after the last change: the commands in the Verify section of KEELSON.md, or the tests Keelson detected.",
    zh: "徽章显示的是最后一次改动之后项目检查的结果。检查命令来自 KEELSON.md 的 Verify 一节，没有写就用 Keelson 识别出的测试。",
  },
  undo: {
    en: "Every turn starts with a snapshot of the project. Undo restores the project files the turn changed, including those changed, created or deleted by shell commands. Files ignored by .gitignore, node_modules, virtual environments and new files over 50 MB are not in the snapshot. The project's own .git is never touched. A file changed again after the turn is listed first and not simply overwritten.",
    zh: "每一轮开始前都会给项目拍快照。撤销会还原这一轮对项目文件的改动，包括 shell 命令修改、新建、删除的文件。快照里没有 .gitignore 忽略的文件、node_modules、虚拟环境和超过 50 MB 的新文件。项目自己的 .git 不会被碰。如果某个文件在这一轮之后又被改过，会先列出来，不会直接覆盖。",
  },
  ledger: {
    en: "Kept outside the conversation and saved after every turn: the goal, your rules word for word, the plan and the files changed. When the context is folded, the ledger goes back in unchanged.",
    zh: "保存在对话之外、每轮落盘：目标、你的规则（原话）、计划、改过的文件。上下文折叠后原样放回。",
  },
};

// ─── Guided-tour captions (keys come from guide.js) ─────────

export const captions = {
  task: {
    en: "A task arrives. From here on the model proposes actions, and the runtime decides whether each one runs.",
    zh: "任务来了。从这里开始，模型提出动作，每个动作能不能执行由运行时决定。",
  },
  gate_read: {
    en: "The model asked to read. The permission gate checked the request and let it through without asking, because reading changes nothing.",
    zh: "模型请求读取内容。权限门检查后直接放行，没有问你，因为读取不会改变任何东西。",
  },
  gate_ask: {
    en: "Undo cannot reverse this action, so the gate has stopped the loop and says why. Nothing runs until someone decides.",
    zh: "这一步撤销不了，所以权限门把循环停住了，并写明了原因。在有人做出决定之前，什么都不会执行。",
  },
  gate_user_deny: {
    en: "Denied. The command did not run. The model receives the refusal as the tool's result and can choose another way.",
    zh: "已拒绝，命令没有执行。模型会收到“被拒绝”这个工具结果，可以换一种做法。",
  },
  gate_user_allow: {
    en: "Approved for this call only. The next call like it asks again, unless you chose this session or this project.",
    zh: "只批准了这一次。下次同样的操作还会再问，除非你选的是“本会话”或“本项目”。",
  },
  gate_auto_deny: {
    en: "The gate refused this call without asking: the current permission mode does not allow it, or it is refused in every mode. The model is told why.",
    zh: "权限门直接拒绝了这次调用：当前权限模式不允许，或者它属于任何模式下都拒绝的操作。原因会告诉模型。",
  },
  tool_edit: {
    en: "A file was changed. The model may only edit a file it has read in this session, so it cannot overwrite something it has not looked at.",
    zh: "文件被修改了。模型只能修改它在本次会话里读过的文件，所以不会覆盖自己没看过的内容。",
  },
  tool_delete: {
    en: "The file was moved to the Recycle Bin. delete_files is the only way to delete, and /undo or the Recycle Bin brings the file back.",
    zh: "文件被移到了回收站。delete_files 是唯一的删除方式，用 /undo 或回收站都能把文件找回来。",
  },
  tool_shell_fail: {
    en: "The command failed. The model receives the exit code and the output, and a failing test often shows it where to look.",
    zh: "命令失败了。模型会收到退出码和输出；失败的测试往往正好说明该看哪里。",
  },
  tool_shell_ok: {
    en: "The command ran and its output went back to the model. What it changed in the project can be undone, because the turn began with a snapshot.",
    zh: "命令执行完毕，输出回给了模型。它对项目文件的改动可以撤销，因为这一轮开始时已经拍了快照。",
  },
  verify: {
    en: "The model says it is done. Keelson has now checked the result, and the badge shows what the checks returned.",
    zh: "模型说做完了。Keelson 随后检查了结果，徽章显示检查返回了什么。",
  },
  undo: {
    en: "Undo: the project files this turn changed are back as they were, and the files it created are removed. /redo applies the turn again.",
    zh: "撤销：这一轮改过的项目文件恢复原样，新建的文件被移除。/redo 可以把这一轮再放回来。",
  },
  skill_used: {
    en: "A stored skill matched this task, so the agent loaded it. An earlier preference carries over to new work this way.",
    zh: "有一条已保存的技能匹配上了这个任务，于是被载入。之前说过的偏好就这样用到新任务里。",
  },
  skill_evolved: {
    en: "In the background, the previous user message was recognised as a lasting rule and turned into a skill. The rule is taken from the user's own words.",
    zh: "在后台，上一句用户输入被识别为一条长期规则，并变成了技能。规则取自用户的原话。",
  },
  context_fold: {
    en: "The conversation was getting too long, so older history was condensed into structured notes. The task ledger went back in unchanged.",
    zh: "对话太长了，较早的历史被压缩成结构化笔记，任务账本原样放回。",
  },
  loop_guard: {
    en: "The same tool kept being called with results that no longer changed. The loop guard skipped the call and told the model to answer with what it has.",
    zh: "同一个工具被一再调用，结果却不再变化。循环保护跳过了这次调用，并让模型用已有信息作答。",
  },
  turn_end: {
    en: "The turn is over. The Overview tab shows what it cost, the cache hit rate, and how many calls the gate allowed, asked about or denied.",
    zh: "这一轮结束了。“概览”标签页显示这一轮的开销、缓存命中率，以及权限门放行、询问、拒绝各多少次。",
  },
};
