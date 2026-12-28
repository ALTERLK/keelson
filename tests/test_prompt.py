"""The prompts for the main agent and its sub-agents: what they say about Keelson has to be true."""

from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

from keelson import commands, memory, prompt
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
