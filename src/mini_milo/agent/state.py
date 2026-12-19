"""Graph state for one chain episode.

Strategy A (baseline): `messages` is the FULL conversation, carried forward
across every step. There is no rollback and no summarisation.
"""
from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    messages: list[dict[str, Any]]  # full conversation (system excluded)
    step_id: str                    # e.g. "CR-07"
    attempt: int                    # 0-based attempt counter for this step
    tool_calls: int                 # tool calls used in the current attempt
    plan_done: bool                 # has the plan node run for this step?
    edits_made: bool                # any successful write/patch this attempt?
    test_streak: int                # consecutive run_tests calls without an edit
    test_nudged: bool               # already nudged about the current streak?
    act_outcome: str                # "tool" | "done" | "" (routing helper)
    visible_passed: bool | None     # result of the visible suite after an act
    step_status: str                # "" | "passed" | "failed"
    prompt_tokens: int              # cumulative tokens for this episode
    completion_tokens: int
    budget_exhausted: bool
