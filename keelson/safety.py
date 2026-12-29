"""What an action can break, decided before it runs.

Two questions, asked of every file path and every shell command:

1. **Where does it land?** :func:`zone` sorts a path into

   * ``workspace`` — inside the project. Checkpoints cover it, so ``/undo``
     takes the change back;
   * ``scratch`` — the temp folder and Keelson's own plan and memory folders;
   * ``outside`` — anywhere else. Allowed, but only after asking;
   * ``protected`` — system folders and Keelson's checkpoint store, and, for
     anything that deletes or moves, also a drive root, the home folder, the
     project folder itself and every folder above those. Never touched.

   Paths are checked *after* expanding ``~``, ``$HOME``, ``$env:NAME``,
   ``%NAME%`` and ``$NAME``. A variable that cannot be expanded is reported,
   not guessed: ``rm -rf $DIR/`` with ``DIR`` unset is ``rm -rf /``.

2. **Can it be undone?** :func:`assess_shell` judges every command in a command
   line, also those in brackets, loops and ``bash -c "…"`` and behind
   ``timeout``, ``uv run`` and the like (``effects.commands_in`` finds them).
   Deleting from the shell is refused outright — ``delete_files`` moves things
   to the Recycle Bin instead. Things ``/undo`` cannot reverse (installing packages, network
   access, ``git push``, history rewrites, writing outside the project; for
   databases, deployments and servers see ``effects.py``) are confirmed, with
   the reason. Everything else runs: as far as the command line shows, it
   changes files in the project, which the checkpoint taken at the start of the
   turn covers, or makes a local commit, which git itself can take back.

This is a guard rail, not a sandbox. A program the command starts (a test
suite, a build script) can still do anything its user account can; see
``docs/safety.md`` for what is and is not covered.
"""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .i18n import pick
from .platforms import IS_WINDOWS

WORKSPACE, SCRATCH, OUTSIDE, PROTECTED = "workspace", "scratch", "outside", "protected"


# ─── paths ───────────────────────────────────────────────────


def _real(path: Path) -> Path:
    try:
        return Path(os.path.realpath(path))
    except (OSError, ValueError):
        return Path(os.path.abspath(path))


def _key(path: Path) -> str:
    text = os.path.normcase(str(path))
    stripped = text.rstrip("\\/")
    return stripped if stripped and not stripped.endswith(":") else text


def _within(child: Path, parent: Path) -> bool:
    c, p = _key(child), _key(parent)
    if c == p:
        return True
    sep = "\\" if IS_WINDOWS else "/"
    return c.startswith(p if p.endswith(sep) else p + sep)


def _system_roots() -> list[Path]:
    if IS_WINDOWS:
        names = ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData")
        found = {os.environ.get(name) for name in names}
        return [_real(Path(p)) for p in found if p]
    return [Path(p) for p in ("/bin", "/sbin", "/usr", "/etc", "/boot", "/lib", "/lib32", "/lib64", "/opt",
                              "/proc", "/sys", "/dev", "/System", "/Library", "/Applications",
                              "/private/etc", "/var/lib")]


def _scratch_roots() -> list[Path]:
    home = paths.user_home()
    return [_real(Path(tempfile.gettempdir())), _real(paths.plans_dir()), _real(home / "memory")]


def checkpoint_store() -> Path:
    """Where checkpoints live; the agent may never touch it."""
    return paths.user_home() / "projects"


def describe_protected(path: Path, workspace: Path | None = None, *, destructive: bool = True) -> str | None:
    """Why ``path`` is off limits, or None if it is not.

    ``destructive``: the action deletes, moves or changes permissions of
    ``path`` itself. Writing a file *into* the home folder is merely outside
    the project; moving the home folder is never allowed.
    """
    p = _real(path)
    ws = _real(workspace or Path.cwd())
    if _within(p, _real(checkpoint_store())):
        return "Keelson's checkpoint store"
    if destructive:
        home = _real(Path.home())
        if _key(p) == _key(Path(p.anchor)):
            return "a drive root" if IS_WINDOWS else "the filesystem root"
        if _within(home, p):
            return "your home folder" if _key(p) == _key(home) else "a folder that contains your home folder"
        if _within(ws, p):
            return "the project folder itself" if _key(p) == _key(ws) else "a folder that contains the project"
    if _within(p, ws):
        return None
    for root in _system_roots():
        if _within(p, root):
            return f"a system folder ({root})"
    return None


def zone(path: Path, workspace: Path | None = None, *, destructive: bool = True) -> str:
    if describe_protected(path, workspace, destructive=destructive):
        return PROTECTED
    p = _real(path)
    if _within(p, _real(workspace or Path.cwd())):
        return WORKSPACE
    if any(_within(p, root) for root in _scratch_roots()):
        return SCRATCH
    return OUTSIDE


# ─── variables ───────────────────────────────────────────────

_VAR = re.compile(
    r"\$\{env:(?P<psenv_b>\w+)\}"         # ${env:NAME}
    r"|\$env:(?P<psenv>\w+)"              # $env:NAME
    r"|%(?P<cmd>\w+)%"                    # %NAME%
    r"|\$\{(?P<brace>\w+)\}"              # ${NAME}
    r"|\$(?P<plain>[A-Za-z_]\w*)",        # $NAME
    re.IGNORECASE,
)
_HOME_NAMES = {"home", "userprofile"}


def expand(text: str, local: dict[str, str | None] | None = None, *,
           cwd: Path | None = None) -> tuple[str, list[str]]:
    """Expand ``~`` and variables the way the shell would; also list the ones it could not. ``local``: variables set
    earlier in the command, None for a value that only running it would tell."""
    local = {k.lower(): v for k, v in (local or {}).items()}
    unresolved: list[str] = []

    def env(name: str) -> str | None:
        if name.lower() in _HOME_NAMES:
            return str(Path.home())
        if name.lower() == "pwd":
            return str(cwd or Path.cwd())
        if name.lower() in local:
            return local[name.lower()]
        return os.environ.get(name)   # case-insensitive on Windows, as the shells there are

    def replace(match: re.Match) -> str:
        name = next(g for g in match.groups() if g)
        value = env(name)
        if value is None:
            unresolved.append(match.group(0))
            return match.group(0)
        return value

    out = _VAR.sub(replace, text)
    if out == "~" or out.startswith(("~/", "~\\")):
        out = str(Path.home()) + out[1:]
    return out, unresolved


# ─── commands ────────────────────────────────────────────────


@dataclass
class Change:
    """A command that does more than look, for the user's allow rules."""
    forms: list[str]                      # how a rule may write it: with its launchers, from each of them on, without them
    program: str
    keys: list[str]                       # the ones of `Verdict.rule_keys` that are about this command


@dataclass
class Verdict:
    action: str = "allow"                 # "allow" | "confirm" | "block"
    reasons: list[str] = field(default_factory=list)
    dangerous: bool = False               # a confirm that may never be "always allowed"
    rule_keys: list[str] = field(default_factory=list)   # command prefixes an "always allow" rule covers
    unkeyed: bool = False                 # some part needs confirming that no rule can cover
    read_only: bool = True                # only commands that look at things
    commands: list[str] = field(default_factory=list)    # every command found, for the user's deny rules
    changes: list[Change] = field(default_factory=list)  # the commands an allow rule has to cover

    def need(self, reason: str, *, key: str = "", dangerous: bool = False) -> None:
        if self.action != "block":
            self.action = "confirm"
        if reason not in self.reasons:
            self.reasons.append(reason)
        self.dangerous = self.dangerous or dangerous
        if key and not dangerous:
            if key not in self.rule_keys:
                self.rule_keys.append(key)
        else:
            self.unkeyed = True

    def refuse(self, reason: str) -> None:
        self.action = "block"
        self.read_only = False
        self.reasons.insert(0, reason)

    def add(self, other: Verdict) -> None:
        """Take over what was found out about one command of the line."""
        if other.action == "block":
            self.refuse(other.reasons[0])
        elif other.action == "confirm" and self.action != "block":
            self.action = "confirm"
        self.reasons += [r for r in other.reasons if r not in self.reasons]
        self.rule_keys += [k for k in other.rule_keys if k not in self.rule_keys]
        self.dangerous = self.dangerous or other.dangerous
        self.unkeyed = self.unkeyed or other.unkeyed
        self.read_only = self.read_only and other.read_only
        self.commands += other.commands

    @property
    def can_always_allow(self) -> bool:
        return self.action == "confirm" and not self.dangerous and not self.unkeyed and bool(self.rule_keys)


DELETE_ADVICE = ("Deleting from the shell is turned off in Keelson. Use the delete_files tool instead: it moves "
                 "files to the Recycle Bin, so the deletion can be undone.")

_DELETE_VERBS = {"rm", "rmdir", "rd", "del", "del-cli", "erase", "unlink", "shred", "srm", "remove-item", "ri", "rimraf",
                 "remove-itemproperty"}
_NET_DELETE = re.compile(r"\[(?:System\.)?IO\.(?:File|Directory)\]::Delete\(", re.IGNORECASE)      # PowerShell
_ITEM_DELETE = re.compile(r"(?:\)|\$\w+)\.Delete\(", re.IGNORECASE)
_LAUNCHERS = {"sudo", "doas", "nohup", "time", "exec", "command", "builtin", "env", "xargs", "call", "&", ".",
              "start", "nice", "ionice", "timeout", "watch", "-exec", "-execdir", "-ok", "foreach-object", "%"}
_WRITE_VERBS = {"mv", "move", "move-item", "mi", "cp", "copy", "copy-item", "cpi", "xcopy", "robocopy", "ren",
                "rename", "rename-item", "rni", "mkdir", "md", "new-item", "ni", "touch", "set-content", "sc",
                "add-content", "ac", "out-file", "tee", "tee-object", "ln", "chmod", "chown", "icacls", "takeown",
                "attrib", "install", "clear-content", "clc", "expand-archive", "tar", "unzip", "7z", "rsync"}
_DESTRUCTIVE_VERBS = {"mv", "move", "move-item", "mi", "ren", "rename", "rename-item", "rni", "robocopy", "rsync",
                      "chmod", "chown", "icacls", "takeown", "attrib", "clear-content", "clc"}
_CD_VERBS = {"cd", "chdir", "set-location", "sl", "pushd", "push-location"}
_SYNTAX = {"[", "[[", "case", "for", "function", "where-object"}           # with what follows; commands in a block are found
_SYNTAX_ALONE = {"break", "catch", "continue", "done", "else", "elseif", "esac", "fi", "finally", "foreach", "return", "try"}
_SYSTEM = {"mkfs", "format", "diskpart", "fdisk", "parted", "shutdown", "reboot", "halt", "poweroff",
           "stop-computer", "restart-computer", "bcdedit", "vssadmin", "wipefs", "cipher", "format-volume",
           "clear-disk", "initialize-disk", "remove-partition", "reg"}
# Commands that erase disks or partitions (with mkfs.*, `dd of=/dev/...` and `format X:`): refused outright.
_WIPE = {"format-volume", "clear-disk", "initialize-disk", "remove-partition", "wipefs", "diskpart"}
_ELEVATE = {"sudo", "doas", "runas", "su", "gsudo"}
_KILL = {"kill", "pkill", "killall", "taskkill", "stop-process", "spps", "tskill"}
_NETWORK = {"curl", "wget", "invoke-webrequest", "iwr", "invoke-restmethod", "irm", "ssh", "scp", "sftp", "ftp",
            "nc", "ncat", "telnet", "start-bitstransfer", "aria2c", "axel", "curlie", "http", "https", "httpie", "lynx",
            "wget2", "xh", "xhs"}
_SSH_VALUES = {f"-{letter}" for letter in "BbcDEeFIiJLlmOopQRSWw"}      # options of ssh with a value
_REMOTE_PATH = re.compile(r"(?!-)(?:rsync://|[\w.-]+@[\w.-]+:|[\w.-]{2,}:)")      # host:path, not C:\path
_INSTALLERS = {      # subcommands of one or two words
    "pip": {"install", "uninstall", "download", "wheel"}, "pip3": {"install", "uninstall", "download", "wheel"},
    "uv": {"add", "remove", "pip", "tool", "sync"}, "poetry": {"add", "remove", "install", "update", "publish"},
    "pipenv": {"install", "uninstall", "update", "upgrade", "sync"}, "pdm": {"add", "remove", "install", "update", "sync"},
    "rye": {"add", "remove", "sync", "install", "uninstall"}, "pixi": {"add", "remove", "install", "update", "global"},
    "hatch": {"env create"},
    "npm": {"install", "i", "ci", "add", "uninstall", "remove", "rm", "update", "up", "publish", "link", "exec", "x",
            "create", "audit fix"},
    "yarn": {"", "add", "install", "remove", "upgrade", "global", "publish", "dlx", "create"},
    "pnpm": {"add", "install", "i", "remove", "rm", "update", "up", "publish", "dlx", "create"},
    "bun": {"add", "install", "i", "remove", "rm", "update", "publish", "x", "create"},
    "deno": {"add", "install", "remove", "uninstall"},
    "cargo": {"install", "add", "remove", "rm", "publish", "uninstall", "update", "binstall"},
    "go": {"get", "install", "mod download", "mod tidy"}, "gem": {"install", "uninstall", "update", "push"},
    "bundle": {"", "install", "update", "add"}, "rustup": {"update", "install", "component add", "target add"},
    "conda": {"install", "create", "remove", "update", "uninstall", "env create", "env update"},
    "mamba": {"install", "create", "remove", "update", "env create"}, "micromamba": {"install", "create", "remove", "update"},
    "apt": {"install", "remove", "purge", "upgrade", "update"}, "apt-get": {"install", "remove", "purge", "upgrade", "update"},
    "yum": {"install", "remove"}, "dnf": {"install", "remove"}, "pacman": {"-s", "-r", "-syu"},
    "apk": {"add", "del", "upgrade", "update"}, "zypper": {"install", "in", "remove", "rm", "update", "up"},
    "snap": {"install", "remove", "refresh"}, "flatpak": {"install", "uninstall", "update"},
    "port": {"install", "uninstall", "upgrade"},
    "brew": {"install", "uninstall", "upgrade", "reinstall"}, "winget": {"install", "uninstall", "upgrade"},
    "choco": {"install", "uninstall", "upgrade"}, "scoop": {"install", "uninstall", "update"},
    "nvm": {"install", "uninstall"}, "fnm": {"install", "uninstall"}, "pyenv": {"install", "uninstall"},
    "asdf": {"install", "uninstall"}, "mise": {"install", "use", "uninstall", "upgrade"},
    "composer": {"require", "install", "update", "remove", "create-project"}, "dotnet": {"add", "tool", "restore"},
    "nuget": {"install", "restore", "update"}, "pod": {"install", "update"}, "luarocks": {"install", "remove"},
    "flutter": {"pub get", "pub add", "pub upgrade"}, "dart": {"pub get", "pub add", "pub upgrade"},
    "mix": {"deps.get", "deps.update"}, "vcpkg": {"install", "remove"}, "conan": {"install"},
    "cabal": {"install", "update"}, "opam": {"install", "remove", "update", "upgrade"},
    "playwright": {"install"}, "helm": {"repo add", "plugin install"},
    "twine": {"upload"}, "docker": {"push", "pull", "login", "compose pull"}, "podman": {"push", "pull", "login"},
}
_ALWAYS_INSTALL = {"npx", "pipx", "install-module", "install-package", "install-psresource", "install-script",
                   "update-module", "uvx", "bunx", "cpanm"}
# After these comes the name of a script, a package or a file, not of a program: `npm run rm`, `node del`. Of the
# packages, only the ones that are known by name are judged.
_NAMES_NEXT = {"babel-node", "bash", "bun", "bunx", "cargo", "composer", "deno", "go", "lerna", "mise", "node", "npm", "npx",
               "perl", "php", "pnpm", "pnpx", "python", "ruby", "sh", "symfony", "ts-node", "ts-node-dev", "tsx", "uvx",
               "vite-node", "yarn", "zsh"}
_PACKAGES = {"del-cli", "playwright", "rimraf", "shx"}
_RUN_PACKAGES = {"bunx", "dlx", "exec", "npx", "pnpx", "uvx", "x"}         # the program after these is a package's
_PUBLISH = {"publish", "upload"}
_INLINE = {"python": ("-c",), "python3": ("-c",), "py": ("-c",), "node": ("-e", "--eval", "-p"),
           "ruby": ("-e",), "perl": ("-e",), "php": ("-r",)}
_SUBSHELLS = {"bash": ("-c",), "sh": ("-c",), "zsh": ("-c",), "cmd": ("/c", "/k"),
              "powershell": ("-command", "-c"), "pwsh": ("-command", "-c")}
_RUN_INPUT = {*_SUBSHELLS, "eval", "iex", "invoke-expression", "node", "python", "python3"}
_CODE_DELETES = re.compile(
    r"rmtree|os\.remove|os\.unlink|\.unlink\(|os\.rmdir|removedirs|fs\.rm|fs\.unlink|rimraf|"
    r"File\]::Delete|Directory\]::Delete|Remove-Item|FileUtils\.rm|\bunlink\b|"
    r"(?:system|popen|exec\w*|spawn\w*|run|call|check_\w+)\(\s*\[?\s*['\"`](?:rm|rmdir|rd|del)\b",
    re.IGNORECASE,
)
_GIT_HISTORY = {      # (zh, en)
    "rebase": ("会改写 git 历史", "rewrites git history"),
    "filter-branch": ("会改写 git 历史", "rewrites git history"),
    "filter-repo": ("会改写 git 历史", "rewrites git history"),
    "reflog": ("可能丢掉 git 历史", "can drop git history"),
    "update-ref": ("直接移动 git 引用", "moves git refs directly"),
    "gc": ("可能永久丢掉不可达的提交", "can drop unreachable commits for good"),
}
_READ_ONLY = {"ls", "dir", "gci", "get-childitem", "cat", "type", "gc", "get-content", "echo", "write-output",
              "write-host", "pwd", "get-location", "select-string", "sls", "findstr", "where", "which",
              "get-command", "gcm", "get-item", "gi", "test-path", "resolve-path", "measure-object", "sort-object",
              "select-object", "format-table", "format-list", "head", "tail", "wc", "grep", "rg", "find", "tree",
              "date", "get-date", "whoami", "hostname", "env", "printenv", "get-process", "ps", "du", "df",
              "file", "stat", "diff", "fc", "more", "less", "sort", "uniq", "cut", "true", "false", "exit"}
_GIT_READ_ONLY = {"status", "diff", "log", "show", "branch", "rev-parse", "remote", "ls-files", "blame",
                  "describe", "shortlog", "config", "grep", "fetch", "tag", "stash", "version", "help"}


def tokens(segment: str) -> list[str]:
    """Words of one command, quotes removed, backslashes kept (Windows paths)."""
    out, cur, quote, has = [], [], "", False
    for ch in segment:
        if quote:
            if ch == quote:
                quote = ""
            else:
                cur.append(ch)
            continue
        if ch in "'\"":
            quote, has = ch, True
            continue
        if ch.isspace():
            if cur or has:
                out.append("".join(cur))
            cur, has = [], False
            continue
        cur.append(ch)
    if cur or has:
        out.append("".join(cur))
    return out


def _verb(word: str) -> str:
    word = word.lstrip("({&").rstrip(")};").lower()
    word = re.split(r"[\\/]", word)[-1]
    for ext in (".exe", ".cmd", ".bat", ".ps1"):
        if word.endswith(ext):
            word = word[: -len(ext)]
    return word


def _runs_nothing(words: list[str], by: list[str], part: str) -> bool:
    """`cd x`, `done`, `[ -f x ]` or, in PowerShell `$x -gt 3`: no allow rule is needed for these."""
    names = [w.lower() for w in words]
    if names[0] in _CD_VERBS or names[0] in _SYNTAX or _SYNTAX_ALONE.issuperset(names):
        return True
    called = by or "&" in part or "=" in words or re.search(r"\.\w+\(", part)         # & $x, . $x, $x.Save()
    return IS_WINDOWS and words[0][:1] == "$" and not called


def _deletes(words: list[str]) -> bool:
    verb = _verb(words[0])
    if verb != "rimraf" and words[0].lower().endswith((".bat", ".cmd", ".ps1")):       # a script of the project: ./rm.ps1
        return False
    return verb in _DELETE_VERBS or (verb == "find" and "-delete" in words)


_SETS_PS = re.compile(r"^(?:\[[\w.]+\]\s*)?\$(\w+)\s*([-+*/%]?)=(?!=)\s*(.*)$", re.DOTALL)
_TEXT_PS = re.compile(r"'([^'$]*)'|\"((?:[^\"$]|\$(?!\())*)\"|(\d[\d.]*|\$[\w:]+)")
_HERE_PS = re.compile(r"(?:Get-Location|gl|pwd)(?:\s*\|.*)?|\(\s*(?:Get-Location|gl|pwd)\s*\)(?:\.Path)?|\$PWD\.Path", re.IGNORECASE)
_JOIN_PATH = re.compile(r"Join-Path\s+(?:-Path\s+)?(\"[^\"]+\"|'[^']+'|[^\s'\"(){}-][^\s'\"(){}]*)\s+(?:-ChildPath\s+)?"
                        r"(\"[^\"]+\"|'[^']+'|[^\s'\"(){}-][^\s'\"(){}]*)", re.IGNORECASE)
_ASSIGN_SH = re.compile(r"^(?:export\s+|set\s+)?([A-Za-z_]\w*)=(['\"]?)([^'\"$`\s]*)\2\s*$", re.IGNORECASE)
_TEMP_FILE = re.compile(r"\"?\$\(mktemp(?:\s+-d)?\)\"?|\(?New-TemporaryFile\)?(?:\.FullName)?", re.IGNORECASE)
_COMPUTED_SH = re.compile(r"^(?:export\s+)?([A-Za-z_]\w*)=\S*[$`]")
_FOR_SH = re.compile(r"^for\s+([A-Za-z_]\w*)\s+in\s+(.+)$")
_REDIRECT = re.compile(r"(?<![<>\d&])\d?>>?\s*(\"[^\"]*\"|'[^']*'|[^\s;|&]+)|\"[^\"]*\"|'[^']*'")


def _redirect_targets(segment: str) -> list[str]:
    targets = []
    for m in _REDIRECT.finditer(segment):
        raw = (m.group(1) or "").strip("'\"")
        if raw.lower() in ("", "$null", "nul", "/dev/null", "/dev/stdout", "/dev/stderr") or raw.startswith("&"):
            continue
        targets.append(raw)
    return targets


def _written(verb: str, args: list[str]) -> list[str]:
    """The arguments that can be paths. `Set-Content a.txt $text`: the second one is what is written."""
    if verb not in ("set-content", "sc", "add-content", "ac"):
        return args
    positional, paths, option = [], [], ""
    for arg in args:
        if arg.startswith("-") and len(arg) > 1:
            option = arg.lower()
            if option in ("-append", "-asbytestream", "-confirm", "-force", "-nonewline", "-passthru", "-whatif"):
                option = ""
        elif option:
            if "path".startswith(option[1:]) or option in ("-literalpath", "-filepath", "-lp", "-pspath"):
                paths.append(arg)
            option = ""
        else:
            positional.append(arg)
    return paths or positional[:1]


def _subcommand(words: list[str], start: int) -> str:
    """The first word after ``start`` that is not an option (``git -C x push`` → ``push``)."""
    i = start + 1
    while i < len(words):
        w = words[i]
        if w in ("-C", "-c", "--git-dir", "--work-tree", "--prefix", "--cwd", "--dir") and i + 1 < len(words):
            i += 2
            continue
        if w.startswith("-") and not re.match(r"^-[SR]", w):   # pacman -S / -R are the subcommand
            i += 1
            continue
        return w.lower()
    return ""


class _Assessor:
    def __init__(self, workspace: Path, cwd: Path | None, *, depth: int = 0, away: bool = False) -> None:
        self.workspace = workspace
        self.cwd: Path | None = cwd
        self.depth = depth                # how many `bash -c "…"` this stands in
        self.away = away                  # in a container or on another computer: only deletes are looked for
        self.local: dict[str, str | None] = {}
        self.verdict = Verdict()
        self.folders: list[Path | None] = []      # where we were before each open `(`

    def check_target(self, raw: str, verb: str, segment: str) -> None:
        """A path argument of a command that writes, moves or changes permissions."""
        if not raw or raw.startswith("-"):
            return
        text, unresolved = expand(raw, self.local, cwd=self.cwd)
        computed = [n for n in unresolved if n.strip("${}").lower() in {name.lower() for name in self.local}]
        if computed == unresolved and not text.startswith(tuple(computed)):     # backup-$date.txt: the folder is known
            for name in computed:
                text = text.replace(name, "_")
            unresolved = []
        if unresolved:
            names = ", ".join(unresolved)
            if computed == unresolved:
                self.verdict.need(pick(f"`{segment}` 用到了 {names}，它的值要运行后才知道，可能写到别的文件夹",
                                       f"`{segment}` uses {names}, whose value is only known once it runs, so it could act "
                                       "on a different folder than intended"), dangerous=True)
                return
            self.verdict.need(pick(f"`{segment}` 用到了 {names}，这里没有设置，可能作用到别的文件夹",
                                   f"`{segment}` uses {names}, which is not set here, so it could act "
                                   "on a different folder than intended"), dangerous=True)
            return
        path = Path(text)
        if not path.is_absolute():
            if self.cwd is None:
                self.verdict.need(pick(f"`{segment}` 在 `cd` 之后运行，而那个文件夹推算不出来",
                                       f"`{segment}` runs after a `cd` to a folder that could not be worked out"),
                                  dangerous=True)
                return
            path = self.cwd / path
        destructive = verb in _DESTRUCTIVE_VERBS
        why = describe_protected(path, self.workspace, destructive=destructive)
        if why:
            self.verdict.refuse(f"Refused: `{segment}` would change {why} ({path}). Keelson never writes, moves "
                                "or deletes there.")
            return
        if zone(path, self.workspace, destructive=destructive) == OUTSIDE:
            self.verdict.need(pick(f"写到项目外（{path}），/undo 撤不回来",
                                   f"writes outside the project ({path}); /undo cannot take that back"))

    def part(self, part: str, source: str) -> None:
        """One part of the command line; ``source``: the part whose output it reads."""
        from .effects import _effects, commands_in, printed, shown, texts_in

        if self._assign(part):
            return
        seg = shown(part)
        balance = 0 if IS_WINDOWS else part.count("(") - part.count(")")
        here = self.cwd
        if balance > 0:                   # (cd x && …), where the `cd` counts up to the bracket; not so in PowerShell
            self.folders.append(here)
        found: list[Change] = []
        looks = []                        # which of these only look at something
        for words, by, inside in commands_in(part, self.local):
            line, self.verdict = self.verdict, Verdict()              # what this command does is kept apart
            if any(_verb(w) in _ELEVATE for w in by) and not self.away:
                self._elevated(seg)
            if words:
                self._note(by, words)
                forms = list(self.verdict.commands)
                self._command(seg, words, printed(source) if source else [])
                if not _runs_nothing(words, by, part):
                    keys = [*self.verdict.rule_keys, *(e.key for e in _effects(words, self.depth) if e.key)]
                    found.append(Change(forms, words[0], keys))
                    looks.append(self.verdict.read_only and not keys)
            elif by:
                self._note(by, [])
            line.add(self.verdict)
            self.verdict = line
            if inside and balance == 0 and not IS_WINDOWS:
                self.cwd = here
            if self.verdict.action == "block":
                return
        if balance < 0 and self.folders:
            self.cwd = self.folders.pop()
        if self.away:
            return
        code = re.sub(r"\"[^\"]*\"|'[^']*'", "_", part)
        if _NET_DELETE.search(code):
            self.verdict.refuse(DELETE_ADVICE)
            return
        if _ITEM_DELETE.search(code):
            self._deleting_code(seg)
        targets = [target for text in texts_in(part) for target in _redirect_targets(text)]
        for target in targets:
            self.verdict.read_only = False
            self.check_target(target, ">", seg)
        if len(found) == 1:
            found[0].forms.append(part)                               # with its quotes, `$out =` and the like
        self.verdict.changes += [c for c, look in zip(found, looks, strict=True) if targets or not look]
        if targets and not found:
            self.verdict.changes.append(Change([part], tokens(part)[0], []))

    def _assign(self, part: str) -> bool:
        """Remember what a variable is set to. True if the part does nothing else."""
        if m := _ASSIGN_SH.match(part):
            self.local[m.group(1)] = expand(m.group(3), self.local, cwd=self.cwd)[0]
            return True
        if m := _COMPUTED_SH.match(part):
            temp = _TEMP_FILE.fullmatch(part.partition("=")[2].strip())
            self.local[m.group(1)] = str(Path(tempfile.gettempdir(), "tmp")) if temp else None
            return bool(temp)
        if (m := _FOR_SH.match(part)) and not IS_WINDOWS:
            items = tokens(m.group(2))
            inside = all(re.match(r"[\w*?.]", i) and ".." not in i for i in items)
            known = not re.search(r"[$`]", m.group(2)) and (inside or len(items) == 1)
            self.local[m.group(1)] = items[0] if known else None
            return False
        m = _SETS_PS.match(part)
        if not m:
            return False
        name, adds, value = m.groups()
        self.local[name] = None
        if text := _TEXT_PS.fullmatch(value.strip()):
            known, missing = expand(text.group(1) or text.group(2) or text.group(3) or "", self.local, cwd=self.cwd)
            if not adds and not missing:
                self.local[name] = known
            return True
        if _HERE_PS.fullmatch(value.strip()) and not adds and self.cwd:
            self.local[name] = str(self.cwd)
            return True
        if _TEMP_FILE.fullmatch(value.strip()) and not adds:
            self.local[name] = str(Path(tempfile.gettempdir(), "tmp"))
            return True
        if (joined := _JOIN_PATH.fullmatch(value.strip())) and not adds:
            path, missing = expand("/".join(w.strip("'\"") for w in joined.groups()), self.local, cwd=self.cwd)
            self.local[name] = None if missing else path
        return False

    def _note(self, by: list[str], words: list[str]) -> None:
        """Keep a command for the deny rules, also from each launcher on: `timeout 5 sudo ls`, `sudo ls`, `ls`."""
        from .effects import _BEFORE_COMMAND, MAX_RUNNERS

        line = [*by, *words]
        starts = [i for i, w in enumerate(by) if _verb(w) in _BEFORE_COMMAND][-MAX_RUNNERS:]
        self.verdict.commands += [" ".join(line[i:]) for i in (*starts, len(by)) if line[i:]]

    def _command(self, seg: str, words: list[str], piped: list[str]) -> None:
        """One command, then the one it runs, if it only runs another: `uv run python -m pip install x`."""
        from .effects import MAX_RUNNERS, inner_code, inner_command, launchers, read_call, runs_others

        runner, away = "", self.away
        for _ in range(MAX_RUNNERS):
            start = launchers(words, runner)
            if any(_verb(w) in _ELEVATE for w in words[:start]) and not away:
                self._elevated(seg)
            words = words[start:]
            if not words:
                return
            call = read_call(words)
            program = call.program
            if runner not in _NAMES_NEXT or program in _PACKAGES:
                if _deletes(words):
                    if away:
                        self.verdict.need(pick(f"`{seg}` 会在容器里或另一台电脑上删除文件，/undo 撤不回来",
                                               f"`{seg}` deletes files in a container or on another computer; /undo cannot "
                                               "take that back"), dangerous=True)
                    else:
                        self.verdict.refuse(DELETE_ADVICE)
                    return
                if not away:
                    self._judge(seg, [_verb(call.first) if program != "python" else program, *call.rest], call.named,
                                behind=bool(runner))
                    if self.verdict.action == "block":
                        return
            if program == "ssh":
                self._remote(call.rest)
                return
            if program in ("eval", "invoke-expression", "iex"):
                self._nested(" ".join(call.rest), away)
                return
            if not runs_others(call):
                return
            code = inner_code(call)
            if code is None and not call.named and program in (*_SUBSHELLS, *_INLINE):
                code = "\n".join(piped) or None                       # echo "…" | bash
            if code is not None and program in _INLINE:
                if _CODE_DELETES.search(code) and not away:
                    self._deleting_code(seg)
                return
            if code is not None:
                self._nested(code, away)
                return
            before, words = inner_command(call)
            away = away or program in ("docker", "nerdctl", "podman")
            module = "-m" in call.rest[:call.plain[0]] if call.plain else False
            runner = "" if program == "python" and module else program
            if runner not in _NAMES_NEXT or _RUN_PACKAGES.intersection([program, *before[-1:]]):
                start = launchers(words, runner)
                self._note(words[:start], words[start:])              # not for `python del.py`, which is no `del`
        if not self.away:
            self._unreadable(seg)

    def _remote(self, rest: list[str]) -> None:
        """ssh [options] host command"""
        i = 0
        while i < len(rest) and rest[i].startswith("-"):
            i += 2 if rest[i] in _SSH_VALUES else 1
        self._nested(" ".join(rest[i + 1:]), True)

    def _nested(self, code: str, away: bool) -> None:
        """Code for another shell: `bash -c "…"`."""
        inner = _assess(code, self.workspace, self.cwd, depth=self.depth + 1, away=away).verdict
        self.verdict.commands += inner.commands
        if inner.action == "block":
            self.verdict.refuse(inner.reasons[0])
        elif inner.action == "confirm":
            for reason in inner.reasons:
                self.verdict.need(reason, dangerous=inner.dangerous)

    def _elevated(self, seg: str) -> None:
        self.verdict.read_only = False
        self.verdict.need(pick(f"`{seg}` 以管理员权限运行", f"`{seg}` runs with administrator rights"), dangerous=True)

    def _deleting_code(self, seg: str) -> None:
        self.verdict.read_only = False
        self.verdict.need(pick(f"`{seg}` 运行的内联代码会删文件，Keelson 没法检查（delete_files 才是删到回收站的做法）",
                               f"`{seg}` runs inline code that deletes files, which Keelson cannot check "
                               "(delete_files deletes into the Recycle Bin)"), dangerous=True)

    def _unreadable(self, seg: str) -> None:
        self.verdict.read_only = False
        self.verdict.need(pick(f"`{seg}` 运行临时拼出来的代码，Keelson 没法事先检查",
                               f"`{seg}` runs code built at run time, which Keelson cannot check"), dangerous=True)

    def _judge(self, seg: str, words: list[str], named: list[str], *, behind: bool) -> None:
        """What one command does itself. ``named``: its words without the options; ``behind``: something else runs it, and
        `pdm run format` may be a script of the project."""
        head, rest = words[0], [w.lower() for w in words[1:]]
        if head not in _READ_ONLY and not (head == "git" and _subcommand(words, 0) in _GIT_READ_ONLY):
            self.verdict.read_only = False

        # Erasing a disk or partition: nothing in the project can bring it back, so never, in any mode.
        if (head in _WIPE or head.startswith("mkfs")
                or (head == "dd" and any(w.startswith("of=") and ("/dev/" in w or "physicaldrive" in w) for w in rest))
                or (head == "format" and any(re.match(r"^[a-z]:\\?$", w) for w in rest))):
            self.verdict.refuse(f"Refused: `{seg}` erases a disk or partition. Keelson never runs that; "
                                "if it is really wanted, the user has to do it themselves.")
            return

        if head in _CD_VERBS:
            target = next((w for w in words[1:] if not w.startswith("-")), "~")
            text, unresolved = expand(target, self.local, cwd=self.cwd)
            if unresolved or self.cwd is None:
                self.cwd = None
            else:
                p = Path(text)
                self.cwd = p if p.is_absolute() else self.cwd / p
            return

        if head in _ELEVATE or (head == "start-process" and "runas" in rest):
            self._elevated(seg)
        if head in _SYSTEM and not behind and not (head == "reg" and _subcommand(words, 0) in ("query", "export")):
            self.verdict.need(pick(f"`{seg}` 会改动系统（磁盘、启动、电源、注册表），无法撤销",
                                   f"`{seg}` changes the system (disks, boot, power, registry); "
                                   "nothing can undo it"), dangerous=True)
        if head in _KILL and not behind:
            self.verdict.need(pick(f"`{seg}` 会结束正在运行的程序", f"`{seg}` stops running programs"), key=head)

        if head == "git":
            self._git(seg, words, 0)
        elif head in ("gh", "glab") and _subcommand(words, 0) not in ("auth", "status", "help", ""):
            site = "GitHub" if head == "gh" else "GitLab"
            self.verdict.need(pick(f"`{seg}` 会操作 {site} 上的内容", f"`{seg}` acts on {site}"),
                              key=f"{head} {_subcommand(words, 0)}")
        elif (head == "hg" and named[:1] == ["push"]) or (head == "svn" and named[:1] in (["commit"], ["ci"])):
            self.verdict.need(pick(f"`{seg}` 会把提交发布到远程仓库，/undo 撤不回来",
                                   f"`{seg}` publishes commits to the remote; /undo cannot take that back"),
                              key=f"{head} {named[0]}")
        elif head in _INSTALLERS or head in _ALWAYS_INSTALL or re.fullmatch(r"pip[\d.]+", head):
            self._installer(seg, words, named, head)
        elif head in _NETWORK or (head == "rsync" and any(_REMOTE_PATH.match(w) for w in words[1:])):
            self.verdict.need(pick(f"`{seg}` 会联网，/undo 管不到", f"`{seg}` uses the network"), key=head)
        elif head in ("eval", "invoke-expression", "iex") or (
                head in ("powershell", "pwsh") and any(re.match(r"-e(?:c|nc\w*)?$", w) for w in rest)):
            self._unreadable(seg)

        if head in _WRITE_VERBS:
            for w in _written(head, words[1:]):
                if IS_WINDOWS and re.match(r"^/[A-Za-z]{1,4}(:\S*)?$", w):    # cmd switches: /s /q /MIR /XD:x
                    continue
                self.check_target(w, head, seg)

    def _git(self, seg: str, words: list[str], at: int) -> None:
        sub = _subcommand(words, at)
        rest = [w for w in words[at + 1:]]
        low = [w.lower() for w in rest]
        if sub == "push":
            force = any(w in ("-f", "--force", "--mirror", "--delete", "-d") or w.startswith(("+", "--force"))
                        for w in low)
            if force:
                self.verdict.need(pick(f"`{seg}` 会覆盖或删除远程仓库上的提交",
                                       f"`{seg}` overwrites or deletes commits on the remote"), dangerous=True)
            else:
                self.verdict.need(pick(f"`{seg}` 会把提交发布到远程仓库，/undo 撤不回来",
                                       f"`{seg}` publishes commits to the remote; /undo cannot take that back"),
                                  key="git push")
        elif sub in ("clone", "pull", "submodule"):
            self.verdict.need(pick(f"`{seg}` 会从网上下载", f"`{seg}` downloads from the network"),
                              key=f"git {sub}")
        elif sub == "clean":
            ignored_too = any(w.startswith("-") and not w.startswith("--") and "x" in w.lower() for w in rest)
            if ignored_too:
                self.verdict.need(pick(f"`{seg}` 会永久删除被忽略的文件，检查点不保存它们",
                                       f"`{seg}` deletes ignored files for good; no checkpoint covers them"),
                                  dangerous=True)
            else:
                self.verdict.need(pick(f"`{seg}` 会删除未跟踪的文件（检查点留有副本）",
                                       f"`{seg}` deletes untracked files (a checkpoint keeps a copy)"), key="git clean")
        elif sub == "reset" and "--hard" in low:
            self.verdict.need(pick(f"`{seg}` 会丢掉未提交的改动并移动分支",
                                   f"`{seg}` discards uncommitted changes and moves the branch"), key="git reset --hard")
        elif sub in ("checkout", "restore") and ("." in rest or "--" in rest) and "--staged" not in low:
            self.verdict.need(pick(f"`{seg}` 会丢掉未提交的改动", f"`{seg}` discards uncommitted changes"),
                              key=f"git {sub}")
        elif sub == "stash" and any(w in ("drop", "clear") for w in low):
            self.verdict.need(pick(f"`{seg}` 会丢掉暂存（stash）的工作", f"`{seg}` throws away stashed work"),
                              dangerous=True)
        elif sub == "branch" and any(w in ("-d", "-D", "--delete") for w in rest):
            self.verdict.need(pick(f"`{seg}` 会删除一个分支", f"`{seg}` deletes a branch"), key="git branch -d")
        elif sub == "tag" and any(w in ("-d", "--delete") for w in low):
            self.verdict.need(pick(f"`{seg}` 会删除一个标签", f"`{seg}` deletes a tag"), key="git tag -d")
        elif sub == "commit" and "--amend" in low:
            self.verdict.need(pick(f"`{seg}` 会改写上一个提交", f"`{seg}` rewrites the last commit"),
                              key="git commit --amend")
        elif sub in _GIT_HISTORY:
            self.verdict.need(f"`{seg}` " + pick(*_GIT_HISTORY[sub]), key=f"git {sub}")

    def _installer(self, seg: str, words: list[str], named: list[str], head: str) -> None:
        if head not in _INSTALLERS and head not in _ALWAYS_INSTALL:
            head = "pip3"                                             # pip3.12
        sub = _subcommand(words, 0) if head == "pacman" else named[0].lower() if named else ""
        if head in _ALWAYS_INSTALL:
            self.verdict.need(pick(f"`{seg}` 会从网上下载并运行包", f"`{seg}` downloads and runs packages from the network"),
                              key=head)
            return
        actions = _INSTALLERS[head]
        if sub not in actions and " ".join(named[:2]).lower() in actions and sub:
            sub = " ".join(named[:2]).lower()
        if sub in actions and (sub or not any(w in ("--help", "--version", "-h", "-v") for w in words)):
            if sub in _PUBLISH or (head in ("docker", "gem", "podman") and sub == "push"):
                self.verdict.need(pick(f"`{seg}` 会发布到公共仓库，发出去就收不回",
                                       f"`{seg}` publishes to a public registry; it cannot be taken back"),
                                  dangerous=True)
            else:
                self.verdict.need(pick(f"`{seg}` 会联网安装、卸载或下载包，/undo 撤不回来",
                                       f"`{seg}` installs, removes or downloads packages over the network; /undo does "
                                       "not reverse that"), key=f"{head} {sub}".strip())


def _assess(command: str, workspace: Path, cwd: Path | None, *, depth: int = 0, away: bool = False) -> _Assessor:
    from .effects import MAX_DEPTH, commands_in, parts_of, shown

    assessor = _Assessor(workspace, cwd, depth=depth, away=away)
    if depth > MAX_DEPTH:
        assessor._unreadable(shown(command))
        return assessor
    fetched = False                       # does the part before the `|` download something?
    for part, source in parts_of(command):
        assessor.part(part, source)
        if assessor.verdict.action == "block":
            break
        found = [c for c in commands_in(part, assessor.local) if c.words]
        loads = [c for c in found if _verb(c.words[0]) in _NETWORK]
        runs = any(_verb(c.words[0]) in _RUN_INPUT and not c.inside for c in found)
        if runs and (source and fetched or any(c.inside for c in loads)):
            assessor.verdict.need(pick("下载一段脚本并直接运行", "downloads a script and runs it straight away"), dangerous=True)
        fetched = bool(loads) or (bool(source) and fetched)
    return assessor


def assess_shell(command: str, *, workspace: Path | None = None, cwd: Path | None = None) -> Verdict:
    from .effects import EFFECTS, effects_of

    ws = _real(workspace or Path.cwd())
    assessor = _assess(command, ws, cwd or ws)
    verdict = assessor.verdict
    if verdict.action != "block":
        for part, effect in effects_of(command, assessor.local):      # looks into `bash -c "…"` by itself
            verdict.need(f"`{part}` " + pick(*EFFECTS[effect.what]), key=effect.key, dangerous=effect.once)
    return verdict


_VERB_ZH = {"write": "写", "delete": "删除"}


def assess_path(path: Path, *, verb: str = "write", workspace: Path | None = None) -> Verdict:
    """The verdict for a file tool (write_file, edit_file, delete_files) on one path."""
    verdict = Verdict(read_only=False)
    destructive = verb == "delete"
    why = describe_protected(path, workspace, destructive=destructive)
    if why:
        verdict.refuse(f"Refused: {path} is {why}. Keelson never {verb}s there.")
        return verdict
    if zone(path, workspace, destructive=destructive) == OUTSIDE:
        verdict.need(pick(f"{_VERB_ZH.get(verb, verb)}项目外的文件（{path}），/undo 撤不回来",
                          f"{verb}s outside the project ({path})"))
    return verdict
