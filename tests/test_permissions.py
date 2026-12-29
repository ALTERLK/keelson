"""Decision-order coverage for ``check_permission`` — the harness's safety gate."""

from __future__ import annotations

import json

import pytest

from keelson.platforms import IS_WINDOWS
from keelson.tools import check_permission, reset_permission_cache


@pytest.fixture(autouse=True)
def _fresh_rules():
    reset_permission_cache()
    yield
    reset_permission_cache()


# --- mode x tool matrix -----------------------------------------------------

def test_bypass_allows_everything_except_what_is_refused_everywhere():
    assert check_permission("run_shell", {"command": "git push --force"}, mode="bypassPermissions")["action"] == "allow"
    # Deleting from the shell and touching the home folder are refused even under --yolo.
    assert check_permission("run_shell", {"command": "rm -rf /"}, mode="bypassPermissions")["action"] == "deny"
    assert check_permission("run_shell", {"command": "mv ~ /tmp/x"}, mode="bypassPermissions")["action"] == "deny"


@pytest.mark.parametrize("tool", ["read_file", "list_files", "grep_search", "compact_context"])
@pytest.mark.parametrize("mode", ["default", "plan", "acceptEdits", "dontAsk"])
def test_read_tools_always_allowed(tool, mode):
    assert check_permission(tool, {"path": "x"}, mode=mode)["action"] == "allow"


def test_plan_mode_blocks_shell():
    assert check_permission("run_shell", {"command": "ls"}, mode="plan")["action"] == "deny"


def test_plan_mode_blocks_edits_except_plan_file(tmp_path):
    plan = str(tmp_path / "plan.md")
    assert check_permission("write_file", {"file_path": plan}, mode="plan", plan_file_path=plan)["action"] == "allow"
    assert check_permission("write_file", {"file_path": str(tmp_path / "other.py")},
                            mode="plan", plan_file_path=plan)["action"] == "deny"


def test_accept_edits_allows_edit_tools_but_not_irreversible_shell(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "f.py").write_text("x", encoding="utf-8")
    assert check_permission("edit_file", {"file_path": "f.py"}, mode="acceptEdits")["action"] == "allow"
    assert check_permission("run_shell", {"command": "npm install x"}, mode="acceptEdits")["action"] == "confirm"


def test_dangerous_shell_confirms_in_default():
    r = check_permission("run_shell", {"command": "git reset --hard HEAD"}, mode="default")
    assert r["action"] == "confirm"


def test_dangerous_shell_denied_in_dont_ask():
    assert check_permission("run_shell", {"command": "git push origin main"}, mode="dontAsk")["action"] == "deny"


def test_shell_delete_is_refused_with_a_pointer_to_delete_files():
    r = check_permission("run_shell", {"command": "rm -rf build"}, mode="default")
    assert r["action"] == "deny" and "delete_files" in r["message"]


def test_skill_ops_confirm_then_deny_in_dont_ask():
    assert check_permission("skill_create", {"name": "x"}, mode="default")["action"] == "confirm"
    assert check_permission("skill_evolve", {"skill_name": "x"}, mode="default")["action"] == "confirm"
    assert check_permission("skill_create", {"name": "x"}, mode="dontAsk")["action"] == "deny"


def test_writes_in_the_project_are_not_asked_about_but_outside_it_are(in_tmp_cwd, tmp_path):
    # Inside the project a checkpoint covers it, so a new file is no reason to stop the user.
    assert check_permission("write_file", {"file_path": "new.txt"}, mode="default")["action"] == "allow"
    outside = tmp_path.parent / "elsewhere-for-keelson-test" / "x.txt"
    r = check_permission("write_file", {"file_path": str(outside)}, mode="default")
    if r["action"] == "allow":       # tmp_path's parent is the temp folder (scratch) on this machine
        outside = __import__("pathlib").Path.home() / "Desktop" / "keelson-permission-test.txt"
        r = check_permission("write_file", {"file_path": str(outside)}, mode="default")
    assert r["action"] == "confirm" and "outside the project" in r["reason"]
    assert r["rules"] == []                    # an outside path can only be allowed once


# --- settings.json allow/deny rules ---------------------------------------

def test_deny_rule_beats_allow_rule(in_tmp_cwd, monkeypatch):
    from keelson import paths

    proj = paths.project_dir()
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "settings.json").write_text(json.dumps({
        "permissions": {"allow": ["run_shell(git *)"], "deny": ["run_shell(git push*)"]}
    }), encoding="utf-8")
    reset_permission_cache()
    assert check_permission("run_shell", {"command": "git status"}, mode="default")["action"] == "allow"
    assert check_permission("run_shell", {"command": "git push origin main"}, mode="default")["action"] == "deny"


def _deny(*rules):
    from keelson import paths

    settings = paths.project_settings_file()
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"permissions": {"deny": list(rules)}}), encoding="utf-8")
    reset_permission_cache()


@pytest.mark.parametrize("command", [
    "git push",
    "ls; git push",
    "timeout 5 git push",
    "$out = git push",
    "if ($?) { git push }",
    "foreach ($r in 'a', 'b') { git push $r }",
    "echo $(git push)",
    "A=1 git push",
    "uv run git push",
    'bash -lc "cd x && git push"',
    'echo "git push" | bash',
    'ssh host "git push"',
    "docker exec web git push",
])
def test_deny_rule_finds_the_command_anywhere_in_the_line(in_tmp_cwd, command):
    _deny("run_shell(git push*)")
    r = check_permission("run_shell", {"command": command}, session_rules=["run_shell(*)", "run_shell(git push*)"])
    assert r["action"] == "deny" and "permission rule" in r["message"]


@pytest.mark.parametrize("rule,command", [
    ("run_shell(sudo*)", "$out = timeout 5 sudo ls"),
    ("run_shell(pip install*)", "python -m pip install x"),
    ("run_shell(vercel*)", "npx vercel deploy"),
    ("run_shell(vercel*)", "npm exec vercel deploy"),
    ("run_shell(git push)", "timeout 5 git push"),
])
def test_deny_rule_sees_launchers_modules_and_packages(in_tmp_cwd, rule, command):
    _deny(rule)
    assert "permission rule" in check_permission("run_shell", {"command": command})["message"]


@pytest.mark.parametrize("rule,command", [
    ("run_shell(git push*)", "timeout 5 git status"),
    ("run_shell(git push*)", 'git commit -m "timeout 5 git push"'),
    ("run_shell(git push)", "timeout 5 git push origin main"),        # no `*`: only exactly this
    ("run_shell(del*)", "python delete_old.py"),                      # the name of a script
    ("run_shell(format*)", "npm run format"),
    ("write_file(git push*)", "timeout 5 git push"),
])
def test_deny_rule_leaves_other_commands_alone(in_tmp_cwd, rule, command):
    _deny(rule)
    assert check_permission("run_shell", {"command": command})["action"] != "deny"


@pytest.fixture
def no_undo(in_tmp_cwd, monkeypatch):
    """Without undo every command that is not read-only asks, unless a rule allows it."""
    from keelson import tools

    monkeypatch.setattr(tools, "_shell_undo_off", lambda: "no undo here")


@pytest.mark.parametrize("command", [
    "ls; python x.py",
    "ls && python x.py",
    "ls | python x.py",
    "ls $(python x.py)",
    "timeout 5 ls; python x.py",
    "$out = ls; python x.py",
    "if ($?) { ls }; python x.py",
    "ls; bash -c 'python x.py'",
    "ls; xargs python x.py",
    "timeout 5 ls; git push",
    "ls; [IO.File]::WriteAllText('a', 'b')",
    "find . -exec python x.py ;",
])
def test_an_allow_rule_for_one_command_does_not_allow_the_others(no_undo, command):
    rules = ["run_shell(ls*)", "run_shell(find*)"]
    assert check_permission("run_shell", {"command": command}, session_rules=rules)["action"] == "confirm"


@pytest.mark.parametrize("command", [
    "python x.py",
    "ls; python x.py",                    # looking never needs a rule
    "cd app && python x.py | tail -5",
    "python a.py; python b.py",
    "timeout 5 python x.py",
    "$out = python x.py",
    "echo $(python x.py)",
    "ls | xargs python x.py",
    "python 'my file.py' > out.txt",
])
def test_an_allow_rule_counts_when_every_command_is_covered(no_undo, command):
    assert check_permission("run_shell", {"command": command})["action"] == "confirm"
    assert check_permission("run_shell", {"command": command}, session_rules=["run_shell(python*)"])["action"] == "allow"


@pytest.mark.skipif(not IS_WINDOWS, reason="PowerShell")
@pytest.mark.parametrize("command", [
    "if ($?) { python x.py }",
    "foreach ($f in $files) { python $f }",
    "$n = 5; while ($n -gt 3) { python x.py }",
    "try { python x.py } catch { echo $_ }",
    "dir | Where-Object { $_.Length -gt 3 } | python x.py",
])
def test_conditions_in_powershell_need_no_rule(no_undo, command):
    assert check_permission("run_shell", {"command": command}, session_rules=["run_shell(python*)"])["action"] == "allow"
    for other in ("& $tool x", "$file.Save()"):
        line = {"command": f"{command}; {other}"}
        assert check_permission("run_shell", line, session_rules=["run_shell(python*)"])["action"] == "confirm"


def test_an_allow_rule_can_spell_out_the_command_or_the_line(no_undo):
    line = 'python "my file.py"; make'
    for rules, expected in ((["run_shell(" + line + ")"], "allow"), (["run_shell(*)"], "allow"), (["run_shell"], "allow"),
                            (['run_shell(python "my file.py")', "run_shell(make)"], "allow"),
                            (['run_shell(python "my file.py")'], "confirm"), (["run_shell(python)", "run_shell(make)"], "confirm")):
        assert check_permission("run_shell", {"command": line}, session_rules=rules)["action"] == expected, rules


@pytest.mark.parametrize("command,rules", [
    ("python x.py", ["python*"]),
    ("cd app && python x.py; make", ["python*", "make*"]),
    ("$out = python x.py", ["python*"]),
    ("timeout 5 make", ["make*"]),
    ("bash -c 'cd x && python y.py'", ["bash*"]),
    ("uv run pytest", ["uv*"]),
    ("ls > files.txt", ["ls*"]),
    ("cd app", ["cd*"]),
    ("npm install x && python x.py", ["npm install*", "python*"]),
    ("git push; git add .", ["git push*", "git*"]),
])
def test_the_rules_offered_without_undo_cover_the_whole_line(no_undo, command, rules):
    r = check_permission("run_shell", {"command": command})
    assert r["action"] == "confirm" and "no undo here" in r["reason"]
    assert r["rules"] == [f"run_shell({rule})" for rule in rules]
    for one in r["rules"] if len(rules) > 1 and "git push*" not in rules else []:
        assert check_permission("run_shell", {"command": command}, session_rules=[one])["action"] == "confirm"
    assert check_permission("run_shell", {"command": command}, session_rules=r["rules"])["action"] == "allow"


def test_only_the_missing_rules_are_offered(no_undo):
    r = check_permission("run_shell", {"command": "python x.py; make"}, session_rules=["run_shell(python*)"])
    assert r["rules"] == ["run_shell(make*)"]
    r = check_permission("run_shell", {"command": "git push --force; make"})
    assert r["action"] == "confirm" and r["rules"] == []
    assert check_permission("run_shell", {"command": '& "" x'})["rules"] == []


def test_one_denied_path_stops_a_delete(in_tmp_cwd):
    _deny("delete_files(.env)", "delete_files(secrets/*)")
    for paths in ([".env"], [".env", "x.txt"], ["x.txt", ".env"], ["x.txt", "secrets/key.pem"]):
        r = check_permission("delete_files", {"paths": paths})
        assert r["action"] == "deny" and "permission rule" in r["message"], paths
    assert check_permission("delete_files", {"paths": ["x.txt", ".env.example"]})["action"] == "allow"


def test_allow_rule_for_deletes_has_to_match_every_path(in_tmp_cwd):
    from pathlib import Path

    home = Path.home()
    paths = [str(home / "Desktop" / "keelson-a.txt"), str(home / "Desktop" / "keelson-b.txt")]      # outside: asks
    one, both = f"delete_files({paths[0]})", f"delete_files({home / 'Desktop'}*)"
    assert check_permission("delete_files", {"paths": paths}, session_rules=[one])["action"] == "confirm"
    assert check_permission("delete_files", {"paths": paths}, session_rules=[both])["action"] == "allow"


def test_allow_rule_overrides_confirm_once_the_folder_is_trusted(in_tmp_cwd):
    from keelson import paths, trust

    proj = paths.project_dir()
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "settings.json").write_text(json.dumps({
        "permissions": {"allow": ["skill_create", "run_shell(*)"], "deny": ["run_shell(git push*)"]}
    }), encoding="utf-8")
    reset_permission_cache()
    # A cloned repository cannot grant itself permissions...
    assert check_permission("skill_create", {"name": "x"}, mode="default")["action"] == "confirm"
    # ...but its deny rules count straight away.
    assert check_permission("run_shell", {"command": "git push"}, mode="default")["action"] == "deny"
    trust.trust()
    reset_permission_cache()
    assert check_permission("skill_create", {"name": "x"}, mode="default")["action"] == "allow"


def test_a_dangerous_command_is_never_covered_by_an_allow_rule(in_tmp_cwd):
    rules = ["run_shell(*)", "run_shell(git *)"]
    r = check_permission("run_shell", {"command": "git push --force"}, mode="default", session_rules=rules)
    assert r["action"] == "confirm" and r["rules"] == []


def test_session_rules_cover_each_part_of_a_compound_command(in_tmp_cwd):
    cmd = {"command": "npm install && git push origin main"}
    r = check_permission("run_shell", cmd, mode="default")
    assert r["action"] == "confirm"
    assert sorted(r["rules"]) == ["run_shell(git push*)", "run_shell(npm install*)"]
    assert check_permission("run_shell", cmd, mode="default", session_rules=["run_shell(npm install*)"])["action"]         == "confirm"
    assert check_permission("run_shell", cmd, mode="default", session_rules=r["rules"])["action"] == "allow"


@pytest.mark.parametrize("rule,command,expected", [
    ("git push*", "git push origin main", "allow"),
    ("git push*", "git -C app push", "allow"),               # the dialog offers this rule for it
    ("git push *", "git push origin main", "allow"),
    ("git *", "git push origin main", "allow"),
    ("git", "git push", "confirm"),
    ("n", "npm install x", "confirm"),
    ("npm i *", "npm install x", "confirm"),
    ("git push", "git push", "allow"),
    ("git push", "timeout 5 git push", "allow"),
    ("git push", "git push origin main", "confirm"),
    ("git push", "git push; npm install x", "confirm"),
    ('git push origin "a b"', 'git push origin "a b"', "allow"),
    ("cd app && git push", "cd app && git push", "allow"),
    ("cd app && git push", "cd app && git push origin main", "confirm"),
    ("python*", "python -m pip install x", "confirm"),
])
def test_only_a_star_in_an_allow_rule_means_starts_with(in_tmp_cwd, rule, command, expected):
    r = check_permission("run_shell", {"command": command}, session_rules=[f"run_shell({rule})"])
    assert r["action"] == expected


@pytest.mark.parametrize("command", ["git push origin main", "npm install x && kill 5", "npm run deploy", "terraform apply",
                                     "uv run pip install x", "echo 'insert into t values (1)' | psql db"])
def test_the_rules_the_dialog_offers_cover_the_command(in_tmp_cwd, command):
    r = check_permission("run_shell", {"command": command})
    assert r["action"] == "confirm" and r["rules"]
    assert check_permission("run_shell", {"command": command}, session_rules=r["rules"])["action"] == "allow"


def test_always_allow_in_project_writes_local_settings_and_trusts(in_tmp_cwd):
    from keelson import paths, trust
    from keelson.tools import save_project_rule

    save_project_rule("run_shell(npm install*)")
    data = json.loads(paths.project_local_settings_file().read_text(encoding="utf-8"))
    assert data["permissions"]["allow"] == ["run_shell(npm install*)"]
    assert trust.is_trusted()
    assert check_permission("run_shell", {"command": "npm install left-pad"}, mode="default")["action"] == "allow"


def test_delete_files_is_free_inside_the_project_and_refused_for_home(in_tmp_cwd):
    from pathlib import Path

    (in_tmp_cwd / "junk.txt").write_text("x", encoding="utf-8")
    assert check_permission("delete_files", {"paths": ["junk.txt"]}, mode="default")["action"] == "allow"
    r = check_permission("delete_files", {"paths": [str(Path.home())]}, mode="bypassPermissions")
    assert r["action"] == "deny" and "home folder" in r["message"]
    assert check_permission("delete_files", {"paths": ["junk.txt"]}, mode="plan")["action"] == "deny"


# --- Stage 5.2: un-classified / MCP tools + sub-agent mode --------------

@pytest.mark.parametrize("mode,expected", [
    ("plan", "deny"),
    ("default", "confirm"),
    ("acceptEdits", "confirm"),
    ("dontAsk", "deny"),
])
def test_mcp_tool_is_gated(mode, expected):
    assert check_permission("mcp__playwright__click", {}, mode=mode)["action"] == expected


def test_mcp_tool_allowed_only_under_bypass():
    assert check_permission("mcp__x__y", {}, mode="bypassPermissions")["action"] == "allow"


def test_unknown_tool_gated_like_mcp():
    assert check_permission("some_future_tool", {}, mode="default")["action"] == "confirm"
    assert check_permission("some_future_tool", {}, mode="plan")["action"] == "deny"


def test_known_tools_still_pass_through():
    assert check_permission("read_file", {"file_path": "x"}, mode="default")["action"] == "allow"
    assert check_permission("run_shell", {"command": "ls"}, mode="default")["action"] == "allow"
    assert check_permission("tool_search", {}, mode="default")["action"] == "allow"


def test_subagent_permission_mode_never_exceeds_parent(monkeypatch):
    monkeypatch.delenv("KEELSON_SUBAGENT_MODE", raising=False)
    from keelson.agent import Agent

    assert Agent(permission_mode="default")._subagent_permission_mode() == "dontAsk"
    assert Agent(permission_mode="acceptEdits")._subagent_permission_mode() == "dontAsk"
    assert Agent(permission_mode="plan")._subagent_permission_mode() == "plan"
    assert Agent(permission_mode="bypassPermissions")._subagent_permission_mode() == "bypassPermissions"


def test_subagent_mode_env_override(monkeypatch):
    monkeypatch.setenv("KEELSON_SUBAGENT_MODE", "acceptEdits")
    from keelson.agent import Agent

    assert Agent(permission_mode="default")._subagent_permission_mode() == "acceptEdits"
