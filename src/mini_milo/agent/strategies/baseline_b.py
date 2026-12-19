"""Strategy B: baseline A + test-gated checkpoints with rollback.

Identical to A except that after each scored step the driver commits the
workspace (checkpoint) and, on a failed or crashed step, resets the
workspace to the last checkpoint before the next CR. The agent keeps its
full conversation history; only the code state is restored.
"""
from __future__ import annotations

from typing import Any

from mini_milo.agent.strategies.baseline_a import run_episode as _run_episode


def run_episode(**kwargs: Any) -> list[dict[str, Any]]:
    kwargs["rollback_on_failure"] = True
    return _run_episode(**kwargs)
