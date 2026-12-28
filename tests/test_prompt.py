"""The prompts for the main agent and its sub-agents: what they say about Keelson has to be true."""

from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

import pytest

from keelson import commands, memory, prompt
from keelson.agent import Agent
from keelson.safety import assess_shell
from keelson.subagent import get_sub_agent_config
from keelson.tools import tool_definitions

FIXED = prompt.SYSTEM_PROMPT_TEMPLATE.split("{{")[0]
TOOLS = {tool["name"] for tool in tool_definitions}


def _snake_case_names(text: str) -> set[str]:
    return set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", re.sub(r"<[^>\s]+>", "", text)))


def test_the_prompt_starts_with_the_fixed_text_and_has_no_placeholder_left(in_tmp_cwd):
    built = prompt.build_system_prompt()
    assert built.startswith(FIXED)
    assert "{{" not in built
    assert str(Path.cwd()) in built


def test_after_the_first_placeholder_come_only_labels_and_placeholders():
    rest = prompt.SYSTEM_PROMPT_TEMPLATE[len(FIXED):]
    assert re.sub(r"\{\{\w+\}\}", "", rest).split() == ["Shell:", "Working", "folder:", "Date:"]


def test_it_names_only_tools_and_commands_that_exist():
    assert _snake_case_names(FIXED) - {"node_modules"} <= TOOLS
    slash_commands = set(re.findall(r"(?<!\w)/[a-z]+", FIXED))
    assert slash_commands and slash_commands <= set(commands.names())


def test_the_gate_asks_about_what_the_prompt_says_and_about_nothing_else_it_names(in_tmp_cwd):
    asks = {"installs packages": "pip install x", "uses the network": "curl https://x", "pushes": "git push",
            "rewrites Git history": "git rebase main", "changes a database": "alembic upgrade head",
            "a deployed service": "fly deploy", "servers": "kubectl apply -f x.yml", "removes containers": "docker rm x",
            "writes outside the project": "cp a.txt ~/a.txt", "its name says so": "./deploy.sh"}
    runs = {"a commit runs without a question": "git commit -m x", "so does a script": "python tasks.py"}
    assert [said for said in [*asks, *runs] if said not in FIXED] == []
    assert {command: assess_shell(command).action for command in asks.values()} == dict.fromkeys(asks.values(), "confirm")
    assert {command: assess_shell(command).action for command in runs.values()} == dict.fromkeys(runs.values(), "allow")


def test_it_describes_every_tag_keelson_adds_to_the_conversation():
    package = Path(prompt.__file__).parent
    added = set()
    for module in ("agent", "ledger", "memory", "session_memory", "skills"):
        added |= set(re.findall(r"</([a-z_-]+)>", (package / f"{module}.py").read_text(encoding="utf-8")))
    added.remove("file")  # inside <keelson-context-files>
    assert "<keelson-" in FIXED
    assert set(re.findall(r"<([a-z_-]+)>", FIXED)) == {tag for tag in added if not tag.startswith("keelson-")}


def test_a_memory_written_as_the_prompt_says_is_read_back(in_tmp_cwd):
    section = memory.build_memory_prompt_section()
    form = re.search(r"```markdown\n(.+?)```", section, re.DOTALL).group(1)
    types = re.findall(r"^- (\w+): ", section, re.MULTILINE)
    assert set(types) == memory.VALID_TYPES
    for blank, value in {"<short title>": "Release day", "<user, feedback, project or reference>": "project"}.items():
        assert blank in form
        form = form.replace(blank, value)
    (memory.get_memory_dir() / "project_release_day.md").write_text(form, encoding="utf-8")
    [saved] = memory.list_memories()
    assert (saved.name, saved.type) == ("Release day", "project")
    assert saved.description and saved.content


def test_only_a_memory_older_than_a_day_carries_a_warning():
    now, day = time.time() * 1000, 86_400_000
    assert [bool(memory.memory_freshness_warning(now - age * day)) for age in (0, 1.5, 3)] == [False, False, True]


@pytest.mark.parametrize("agent_type", ["explore", "plan", "general"])
def test_a_sub_agent_prompt_names_only_tools_the_sub_agent_has(agent_type, in_tmp_cwd):
    config = get_sub_agent_config(agent_type)
    named = _snake_case_names(config["system_prompt"])
    assert named and named <= {tool["name"] for tool in config["tools"]}


def _agent(mode: str) -> Agent:
    return Agent(permission_mode=mode, api_base="https://x/v1", api_key="k")


def test_the_plan_mode_text_names_the_plan_file_and_real_tools(in_tmp_cwd):
    agent = _agent("plan")
    text = agent._system_prompt.removeprefix(agent._base_system_prompt)
    assert text and agent._plan_file_path in text
    assert _snake_case_names(text.replace(agent._plan_file_path, "")) <= TOOLS
    assert not [line for line in text.splitlines() if line.startswith(" ")]


@pytest.mark.parametrize("choice, mode, expected", [
    ({"choice": "keep-planning", "feedback": "smaller steps"}, "plan", "smaller steps"),
    ({"choice": "execute"}, "acceptEdits", "1. Rename foo"),
    ({"choice": "clear-and-execute"}, "acceptEdits", "1. Rename foo"),
    ({"choice": "manual-execute"}, "default", "1. Rename foo"),
])
def test_the_answer_to_a_plan_reaches_the_model(choice, mode, expected, in_tmp_cwd):
    agent = _agent("default")
    agent.set_plan_approval_fn(lambda plan: choice)

    async def plan_and_ask() -> str:
        await agent._execute_plan_mode_tool("enter_plan_mode")
        Path(agent._plan_file_path).write_text("1. Rename foo", encoding="utf-8")
        return await agent._execute_plan_mode_tool("exit_plan_mode")

    assert expected in asyncio.run(plan_and_ask())
    assert agent.permission_mode == mode
