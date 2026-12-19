"""Strategy A (baseline): full conversation history carried forward, no
rollback, no memory summaries.

The driver:
  - copies the visible tests (base + hidden tests of earlier steps) in,
  - posts the step's spec as a new user message,
  - runs the graph to a verdict (passed | failed after retries),
  - scores the step with its hidden tests (cumulative) — the score is
    recorded but never shown to the agent,
  - continues to the next step from the agent's own state, win or lose.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver

from mini_milo.agent.graph import GLOBAL_TOKEN_BUDGET, build_graph
from mini_milo.sandbox import Sandbox


def run_episode(
    *,
    sandbox: Sandbox,
    tools: Any,
    model: Any,
    chain_dir: Path,
    steps: list[Path],
    logger: Any,
    checkpoint_path: Path,
    max_steps: int | None = None,
    rollback_on_failure: bool = False,
) -> list[dict[str, Any]]:
    import sqlite3

    steps = steps[:max_steps] if max_steps else steps
    saver = SqliteSaver(sqlite3.connect(str(checkpoint_path), check_same_thread=False))
    graph = build_graph(model, tools, logger, checkpointer=saver)
    config = {
        "configurable": {"thread_id": logger.meta.get("run_id", "episode")},
        "recursion_limit": 200,  # runaway loops fail fast, not at 10k steps
    }

    results: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = []
    tokens = {"prompt_tokens": 0, "completion_tokens": 0}
    budget_exhausted = False
    last_checkpoint: str | None = None  # strategy B: git sha of last passed step

    for index, step_dir in enumerate(steps):
        step_id = step_dir.name
        if budget_exhausted:
            results.append({"step": step_id, "agent": "skipped (budget)"})
            continue

        # 1. Visible tests: base + hidden tests of every earlier step.
        for earlier in steps[:index]:
            for test_file in sorted((earlier / "tests_hidden").glob("test_*.py")):
                sandbox.write_file(
                    f"tests/{test_file.name}",
                    test_file.read_text(encoding="utf-8"),
                )

        # 2. The change request, as a user message in the ongoing conversation.
        spec = (step_dir / "spec.md").read_text(encoding="utf-8")
        messages.append(
            {
                "role": "user",
                "content": (
                    f"NEW CHANGE REQUEST {step_id}. Implement it now.\n\n{spec}\n\n"
                    f"Read the code, make the changes, run the visible tests, "
                    f"then finish. STEP: {step_id}"
                ),
            }
        )
        logger.event("step_start", step=step_id)

        # 3. Run the graph for this step.
        state_in = {
            "messages": messages,
            "step_id": step_id,
            "attempt": 0,
            "tool_calls": 0,
            "plan_done": False,
            "edits_made": False,
            "test_streak": 0,
            "test_nudged": False,
            "act_outcome": "tool",
            "visible_passed": None,
            "step_status": "",
            **tokens,
            "budget_exhausted": False,
        }
        # A crashed step gets one whole-step retry (transient API errors
        # measured: NIM connection drops killed two steps in one episode).
        state_out = None
        for crash_attempt in range(2):
            try:
                state_out = graph.invoke(state_in, config=config)
                break
            except Exception as exc:  # noqa: BLE001 - episode must survive
                logger.event(
                    "step_crashed", step=step_id, crash_attempt=crash_attempt,
                    error=f"{type(exc).__name__}: {exc}"[:300],
                )
                if crash_attempt == 0:
                    logger.event("step_retry_after_crash", step=step_id)
                    state_in = {**state_in, "attempt": 0, "tool_calls": 0}
        if state_out is None:
            results.append({"step": step_id, "agent": "crashed", "scored": False})
            messages = state_in["messages"]
            continue

        messages = state_out["messages"]
        tokens = {
            "prompt_tokens": state_out.get("prompt_tokens", 0),
            "completion_tokens": state_out.get("completion_tokens", 0),
        }
        agent_status = state_out.get("step_status", "failed")
        budget_exhausted = state_out.get("budget_exhausted", False) or (
            tokens["prompt_tokens"] + tokens["completion_tokens"] >= GLOBAL_TOKEN_BUDGET
        )

        # 4. Score with hidden tests (cumulative). Recorded, never shown.
        score = sandbox.score([s / "tests_hidden" for s in steps[: index + 1]])
        logger.event(
            "step_scored", step=step_id, agent_status=agent_status,
            scored_passed=score.passed, tampered=score.tampered,
            suite_tail=score.output.splitlines()[-1] if score.output else "",
        )
        results.append(
            {
                "step": step_id,
                "agent": agent_status,
                "scored": score.passed,
                "tampered": score.tampered,
            }
        )
        logger.event("step_end", **results[-1])

        # Strategy B: test-gated checkpoints with rollback on failure.
        # A passed step is committed; a failed (or crashed) step is rolled
        # back to the last checkpoint so the next CR starts from known-good
        # code. The agent's conversation history is deliberately kept.
        if rollback_on_failure:
            if score.passed:
                commit = sandbox.exec_shell(
                    "cd /workspace && git add -A && "
                    f'git commit -qm "checkpoint: {step_id} passed" && '
                    "git rev-parse HEAD"
                )
                if commit.ok and commit.stdout.strip():
                    last_checkpoint = commit.stdout.strip().splitlines()[-1]
                    logger.event(
                        "checkpoint_created", step=step_id,
                        sha=last_checkpoint[:12],
                    )
            elif last_checkpoint is not None:
                rollback = sandbox.exec_shell(
                    f"cd /workspace && git reset --hard {last_checkpoint}"
                )
                logger.event(
                    "rollback", step=step_id, to=last_checkpoint[:12],
                    ok=rollback.ok,
                )

    return results
