"""Regression tests for the agent action protocol.

The critical harness bug (fixed 2026-12-19) was: models emit several JSON
actions per turn, but the parser kept only the first, silently dropping the
rest. These tests lock in (a) batch parsing and (b) batch *execution*, so a
regression fails the suite instead of quietly corrupting results.
"""
from __future__ import annotations

import json

import pytest

from mini_milo.agent.llm import LLMReply, parse_actions
from mini_milo.agent.graph import build_graph
from mini_milo.tools import ToolReport


# --- parsing ------------------------------------------------------------------


def test_parse_single_action():
    text = '{"action": "tool", "tool": "read_file", "args": {"path": "app/main.py"}}'
    actions = parse_actions(text)
    assert len(actions) == 1
    assert actions[0]["tool"] == "read_file"


def test_parse_batch_in_order():
    text = "\n".join(
        json.dumps({"action": "tool", "tool": "read_file", "args": {"path": p}})
        for p in ("a.py", "b.py", "c.py")
    )
    actions = parse_actions(text)
    assert [a["args"]["path"] for a in actions] == ["a.py", "b.py", "c.py"]


def test_parse_fenced_and_prose():
    text = (
        "Sure! Here you go:\n```json\n"
        '{"action": "tool", "tool": "list_dir", "args": {"path": "app"}}\n```\n'
        'and {"action": "done", "summary": "x"}'
    )
    actions = parse_actions(text)
    assert [a["action"] for a in actions] == ["tool", "done"]


def test_parse_garbage_returns_empty():
    assert parse_actions("no json here at all") == []
    assert parse_actions("{not json") == []


# --- execution (the actual bug: batches must all run) -------------------------


class _RecordingTools:
    """Minimal tool surface that records calls instead of touching Docker."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def read_file(self, path):
        self.calls.append(("read_file", path))
        return ToolReport(True, f"contents of {path}")

    def list_dir(self, path="."):
        self.calls.append(("list_dir", path))
        return ToolReport(True, "app/")

    def write_file(self, path, content):
        self.calls.append(("write_file", path))
        return ToolReport(True, "ok")

    def apply_patch(self, patch):
        self.calls.append(("apply_patch", ""))
        return ToolReport(True, "applied")

    def run_tests(self):
        self.calls.append(("run_tests", ""))
        return ToolReport(True, "8 passed")


class _ScriptedModel:
    def __init__(self, replies):
        self._replies = list(replies)

    def chat(self, messages, max_tokens=4000):
        return LLMReply(self._replies.pop(0))


class _Recorder:
    def event(self, kind, **fields):
        pass


def test_batched_actions_all_execute():
    """The regression test: a batch of 3 reads + done must run all 3 reads."""
    plan_reply = json.dumps({"action": "done", "summary": "plan"})
    batch_reply = "\n".join(
        [
            json.dumps({"action": "tool", "tool": "read_file", "args": {"path": "app/a.py"}}),
            json.dumps({"action": "tool", "tool": "read_file", "args": {"path": "app/b.py"}}),
            json.dumps({"action": "tool", "tool": "read_file", "args": {"path": "app/c.py"}}),
            # a write is required before "done" is accepted (edits guard)
            json.dumps({"action": "tool", "tool": "write_file",
                        "args": {"path": "app/d.py", "content": "x = 1"}}),
            json.dumps({"action": "done", "summary": "finished"}),
        ]
    )
    model = _ScriptedModel([plan_reply, batch_reply])
    tools = _RecordingTools()
    graph = build_graph(model, tools, _Recorder(), checkpointer=None)

    state = graph.invoke(
        {
            "messages": [{"role": "user", "content": "spec STEP: CR-01"}],
            "step_id": "CR-01",
            "attempt": 0,
            "tool_calls": 0,
            "plan_done": False,
            "edits_made": False,
            "test_streak": 0,
            "test_nudged": False,
            "act_outcome": "tool",
            "visible_passed": None,
            "step_status": "",
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "budget_exhausted": False,
        }
    )

    reads = [c for c in tools.calls if c[0] == "read_file"]
    assert [p for _, p in reads] == ["app/a.py", "app/b.py", "app/c.py"], (
        "batched reads were dropped — the parser bug has regressed"
    )
    assert state["step_status"] == "passed"


if __name__ == "__main__":
    import sys

    sys.exit(pytest.main([__file__, "-v"]))
