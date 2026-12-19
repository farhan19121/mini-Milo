"""The agent graph: plan -> act (tool loop) -> run_tests -> decide.

The model speaks a simple text protocol (one JSON object per turn) because
small models follow it far more reliably than native tool-call formats:

    {"action": "tool", "tool": "<name>", "args": {...}}
    {"action": "done", "summary": "..."}

Every node returns full state updates; the driver (strategies/baseline_a.py)
invokes the graph once per step on a shared thread, so the SQLite
checkpointer records every transition for later inspection.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from langgraph.graph import END, StateGraph

from mini_milo.agent.llm import LLMReply, parse_action
from mini_milo.agent.state import AgentState
from mini_milo.tools import AgentTools, ToolError

# --- budget and retry policy (baseline) --------------------------------------
MAX_TOOL_CALLS_PER_ATTEMPT = 30
MAX_TOKENS_PER_CALL = 4000
MAX_ATTEMPTS = 2  # one retry per step
# Measured: one busy CR-01 attempt burns ~500k prompt tokens under strategy A
# (full history resent every call). Budget an episode, not a step.
GLOBAL_TOKEN_BUDGET = 3_000_000

SYSTEM_PROMPT = """\
You are a coding agent working on TinyShop, a FastAPI + SQLite shop backend.
You implement one change request at a time inside a sandboxed workspace.

Rules:
- You may only modify files under app/. The tests folder is read-only.
- Respond with EXACTLY ONE JSON object and nothing else:
  {"action": "tool", "tool": "<name>", "args": { ... }}
  or, when you believe the change request is complete:
  {"action": "done", "summary": "one sentence"}
- Available tools:
  read_file      {"path": "app/services/orders.py"}
  list_dir       {"path": "app"}            (optional, default ".")
  write_file     {"path": "app/x.py", "content": "..."}
  apply_patch    {"patch": "<unified diff>"}
  run_tests      {}                          (runs the visible test suite)
- Read before you write. Run the tests before saying done.
- If tests fail, read the output, fix the cause, and run them again.
- NEVER say done without changing code: reading files and running the
  untouched test suite proves nothing. Implement the change request first.
- Work efficiently: read only the files you actually need (a few, not all),
  then start changing code. Do not repeat an action that already failed.
- Prefer write_file for whole-file changes; use apply_patch only for small,
  surgical edits with exact context lines.
"""


def _result_message(label: str, ok: bool, output: str) -> dict[str, Any]:
    status = "OK" if ok else "FAILED"
    return {"role": "user", "content": f"TOOL RESULT [{label}] {status}:\n{output}"}


def build_graph(
    model: Any,
    tools: AgentTools,
    logger: Any,
    checkpointer: Any = None,
) -> Any:
    """Compile the agent graph. `model` needs a .chat(messages, max_tokens)."""

    def _call(state: AgentState, extra: dict[str, Any]) -> tuple[LLMReply, dict]:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *state["messages"]]
        reply = model.chat(messages, max_tokens=MAX_TOKENS_PER_CALL)
        tokens = {
            "prompt_tokens": state.get("prompt_tokens", 0) + reply.prompt_tokens,
            "completion_tokens": state.get(
                "completion_tokens", 0
            ) + reply.completion_tokens,
        }
        budget_hit = (
            tokens["prompt_tokens"] + tokens["completion_tokens"]
            >= GLOBAL_TOKEN_BUDGET
        )
        return reply, {**tokens, "budget_exhausted": budget_hit}

    # --- nodes ---------------------------------------------------------------

    def plan(state: AgentState) -> dict[str, Any]:
        if state.get("plan_done"):
            return {}
        prompt_extra = {
            "role": "user",
            "content": (
                "Before touching code: reply with the single JSON object "
                '{"action": "done", "summary": "<your 3-5 step plan>"} to '
                "record your plan, then we will start acting."
            ),
        }
        # The plan is recorded as a normal assistant message; using the same
        # protocol keeps parsing uniform.
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *state["messages"],
            prompt_extra,
        ]
        reply = model.chat(messages, max_tokens=MAX_TOKENS_PER_CALL)
        tokens = {
            "prompt_tokens": state.get("prompt_tokens", 0) + reply.prompt_tokens,
            "completion_tokens": state.get("completion_tokens", 0)
            + reply.completion_tokens,
        }
        logger.event(
            "llm_call", step=state.get("step_id"), node="plan",
            prompt_tokens=reply.prompt_tokens,
            completion_tokens=reply.completion_tokens,
        )
        return {
            "messages": [*state["messages"], {"role": "assistant", "content": reply.text}],
            "plan_done": True,
            "act_outcome": "tool",
            **tokens,
        }

    def act(state: AgentState) -> dict[str, Any]:
        if state.get("budget_exhausted"):
            logger.event(
                "budget_exhausted", step=state.get("step_id"),
                prompt_tokens=state.get("prompt_tokens", 0),
                completion_tokens=state.get("completion_tokens", 0),
            )
            return {"step_status": "failed", "act_outcome": ""}
        if state.get("tool_calls", 0) >= MAX_TOOL_CALLS_PER_ATTEMPT:
            # End the attempt: decide() will retry or fail the step. Routing
            # back to act() here would spin forever.
            logger.event("tool_budget_exhausted", step=state.get("step_id"))
            return {"act_outcome": "budget", "visible_passed": None}

        reply, token_updates = _call(state, {})
        logger.event(
            "llm_call", step=state.get("step_id"), node="act",
            attempt=state.get("attempt", 0),
            prompt_tokens=reply.prompt_tokens,
            completion_tokens=reply.completion_tokens,
        )
        action = parse_action(reply.text)
        messages = [*state["messages"], {"role": "assistant", "content": reply.text}]

        if action is None:
            messages.append(
                {
                    "role": "user",
                    "content": "INVALID RESPONSE. Reply with exactly one JSON "
                    'object, e.g. {"action": "tool", "tool": "read_file", '
                    '"args": {"path": "app/main.py"}}.',
                }
            )
            return {
                "messages": messages,
                "tool_calls": state.get("tool_calls", 0) + 1,
                "act_outcome": "tool",
                **token_updates,
            }

        if action.get("action") == "done":
            if not state.get("edits_made"):
                # Deterministic guard rail: "done" with zero edits is an empty
                # change request. Push back once per attempt, budgeted.
                logger.event("done_without_edits", step=state.get("step_id"))
                messages.append(
                    {
                        "role": "user",
                        "content": "REJECTED: you have not modified any code yet. "
                        "Reading files and passing the untouched tests proves "
                        "nothing. Implement the change request now (write_file or "
                        "apply_patch), then run the tests.",
                    }
                )
                return {
                    "messages": messages,
                    "tool_calls": state.get("tool_calls", 0) + 1,
                    "act_outcome": "tool",
                    **token_updates,
                }
            return {"messages": messages, "act_outcome": "done", **token_updates}

        if action.get("action") != "tool":
            messages.append(
                {"role": "user", "content": "INVALID ACTION. Use {\"action\": "
                '"tool"|"done"}.'}
            )
            return {
                "messages": messages,
                "tool_calls": state.get("tool_calls", 0) + 1,
                "act_outcome": "tool",
                **token_updates,
            }

        # Execute one tool call.
        name = action.get("tool", "")
        args = action.get("args") or {}
        try:
            if name == "read_file":
                report = tools.read_file(str(args.get("path", "")))
            elif name == "list_dir":
                report = tools.list_dir(str(args.get("path", ".")))
            elif name == "write_file":
                report = tools.write_file(str(args.get("path", "")), str(args.get("content", "")))
            elif name == "apply_patch":
                report = tools.apply_patch(str(args.get("patch", "")))
            elif name == "run_tests":
                report = tools.run_tests()
            else:
                report = _tool_error(f"unknown tool: {name}")
        except ToolError as exc:
            report = _tool_error(str(exc))

        # Richer logging for post-hoc failure analysis (no secrets, no bulk).
        detail = ""
        if name in ("read_file", "write_file"):
            detail = f"path={args.get('path', '')} chars={len(str(args.get('content', '')))}"
        logger.event(
            "tool_call", step=state.get("step_id"), tool=name, ok=report.ok,
            attempt=state.get("attempt", 0), detail=detail,
        )
        messages.append(_result_message(name, report.ok, report.output))

        edited = name in ("write_file", "apply_patch") and report.ok
        test_streak = state.get("test_streak", 0)
        test_nudged = state.get("test_nudged", False)
        if edited:
            test_streak = 0
            test_nudged = False
        elif name == "run_tests":
            test_streak += 1
            # Loop guard: running tests repeatedly without changing code is a
            # fixation, not work. Nudge once per streak; the budget still caps.
            if test_streak >= 4 and not test_nudged:
                logger.event(
                    "test_loop_nudge", step=state.get("step_id"), streak=test_streak,
                )
                messages.append(
                    {
                        "role": "user",
                        "content": f"You have run the tests {test_streak} times in "
                        "a row without changing any code. If the tests pass, "
                        "reply {\"action\": \"done\"}. If they fail, change the "
                        "code to fix the failure — running them again changes "
                        "nothing.",
                    }
                )
                test_nudged = True

        return {
            "messages": messages,
            "tool_calls": state.get("tool_calls", 0) + 1,
            "edits_made": state.get("edits_made", False) or edited,
            "test_streak": test_streak,
            "test_nudged": test_nudged,
            "act_outcome": "tool",
            **token_updates,
        }

    def _tool_error(message: str) -> Any:
        from mini_milo.tools import ToolReport

        return ToolReport(False, message)

    def run_tests(state: AgentState) -> dict[str, Any]:
        report = tools.run_tests()
        logger.event(
            "visible_tests", step=state.get("step_id"), ok=report.ok,
            attempt=state.get("attempt", 0),
        )
        messages = [
            *state["messages"],
            _result_message("run_tests (visible suite)", report.ok, report.output),
        ]
        return {"messages": messages, "visible_passed": report.ok}

    def decide(state: AgentState) -> dict[str, Any]:
        if state.get("visible_passed"):
            logger.event("step_decision", step=state.get("step_id"), outcome="passed")
            return {"step_status": "passed", "act_outcome": ""}

        attempt = state.get("attempt", 0)
        if attempt + 1 < MAX_ATTEMPTS and not state.get("budget_exhausted"):
            logger.event(
                "step_decision", step=state.get("step_id"),
                outcome="retry", attempt=attempt + 1,
            )
            messages = [
                *state["messages"],
                {
                    "role": "user",
                    "content": f"VISIBLE TESTS FAILED (attempt {attempt + 1} of "
                    f"{MAX_ATTEMPTS}). Read the test output above, find the root "
                    "cause, fix it, and run the tests again.",
                },
            ]
            return {
                "messages": messages,
                "attempt": attempt + 1,
                "tool_calls": 0,
                "visible_passed": None,
                "act_outcome": "tool",
            }

        logger.event("step_decision", step=state.get("step_id"), outcome="failed")
        return {"step_status": "failed", "act_outcome": ""}

    # --- routing ----------------------------------------------------------------

    def after_act(state: AgentState) -> str:
        outcome = state.get("act_outcome", "")
        if state.get("step_status"):
            return END
        if outcome == "done":
            return "run_tests"
        if outcome == "budget":
            return "decide"
        return "act"

    def after_decide(state: AgentState) -> str:
        return END if state.get("step_status") else "act"

    graph = StateGraph(AgentState)
    graph.add_node("plan", plan)
    graph.add_node("act", act)
    graph.add_node("run_tests", run_tests)
    graph.add_node("decide", decide)
    graph.set_entry_point("plan")
    graph.add_edge("plan", "act")
    graph.add_conditional_edges(
        "act", after_act, ["act", "run_tests", "decide", END]
    )
    graph.add_edge("run_tests", "decide")
    graph.add_conditional_edges("decide", after_decide, ["act", END])
    return graph.compile(checkpointer=checkpointer)
