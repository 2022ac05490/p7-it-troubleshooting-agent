"""Shared test fixtures (pytest loads this file automatically).

- temp_db: every test gets its own empty SQLite file, so tests never touch
  data/p07.db and cannot affect each other.
- fake_llm: replaces the real LLM with scripted replies, so tests run without
  Ollama and give the same result every time.
"""

import json
from types import SimpleNamespace

import pytest

import src.memory as memory
import src.orchestrator as orchestrator


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """autouse=True: applied to every test, so no test can write to the real database."""
    monkeypatch.setattr(memory, "DB_PATH", tmp_path / "test.db")


# ---------------------------------------------------------------------------
# Fake LLM
# ---------------------------------------------------------------------------
# The orchestrator only reads response.choices[0].message.content / .tool_calls,
# so SimpleNamespace objects with those attributes are enough to imitate it.

def text_reply(content):
    """A scripted LLM answer with plain text and no tool calls."""
    message = SimpleNamespace(content=content, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def tool_reply(*calls):
    """A scripted LLM answer that requests tools. Each call is (name, args)."""
    tool_calls = [
        SimpleNamespace(
            id=f"call_{i}",
            function=SimpleNamespace(
                name=name,
                # Real API sends arguments as a JSON string; pass a str to send it as-is (e.g. broken JSON).
                arguments=args if isinstance(args, str) else json.dumps(args),
            ),
        )
        for i, (name, args) in enumerate(calls)
    ]
    message = SimpleNamespace(content=None, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeLLM:
    """Returns the scripted replies in order and records every request it receives."""

    def __init__(self):
        self.replies = []
        self.requests = []  # the keyword arguments of each create(...) call
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        # Copy the message list: the orchestrator keeps appending to the same list.
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.replies.pop(0)


@pytest.fixture
def fake_llm(monkeypatch):
    llm = FakeLLM()
    monkeypatch.setattr(orchestrator, "_create_client", lambda: (llm, "fake-model"))
    return llm
