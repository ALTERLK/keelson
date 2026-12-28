"""The system prompt: its fixed part, and whether what it says about Keelson is true."""

from __future__ import annotations

import re
from pathlib import Path

from keelson import commands, prompt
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
