"""When a user message starts the search for relevant memories."""

import asyncio

import pytest

from keelson import memory


@pytest.fixture
def one_memory(tmp_path, monkeypatch):
    (tmp_path / "user_colours.md").write_text(
        "---\nname: colours\ndescription: likes blue buttons\ntype: user\n---\nBlue.\n", encoding="utf-8")
    monkeypatch.setattr(memory, "get_memory_dir", lambda: tmp_path)


def _recalled(query: str) -> list[str]:
    async def pick_all(system: str, user: str) -> str:
        return '{"selected_memories": ["user_colours.md"]}'

    async def run() -> list[str]:
        prefetch = memory.start_memory_prefetch(query, pick_all, set(), 0)
        return [m.content for m in await prefetch.task] if prefetch else []

    return asyncio.run(run())


@pytest.mark.parametrize("query", [
    "make the export button blue", "把导出按钮改成蓝色", "改一下 README", "エクスポートボタンを青くして",
])
def test_a_sentence_starts_the_recall(one_memory, query):
    assert len(_recalled(query)) == 1


@pytest.mark.parametrize("query", ["continue", "  ok  ", "继续", "好的。", "/undo", ""])
def test_a_single_word_does_not(one_memory, query):
    assert _recalled(query) == []
