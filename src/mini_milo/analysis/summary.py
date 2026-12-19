"""Parse trajectory JSONL files into structured run summaries."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class StepSummary:
    step: str
    agent_status: str = "?"          # passed | failed | crashed | skipped
    scored: bool | None = None       # hidden-test verdict
    tampered: list = field(default_factory=list)
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tools: dict = field(default_factory=dict)
    guards: dict = field(default_factory=dict)   # e.g. done_without_edits: 2
    retries: int = 0


@dataclass
class RunSummary:
    run_id: str
    model: str
    strategy: str
    planned_steps: list[str]
    steps: list[StepSummary] = field(default_factory=list)

    @property
    def by_step(self) -> dict[str, StepSummary]:
        return {s.step: s for s in self.steps}

    @property
    def totals(self) -> dict:
        return {
            "calls": sum(s.calls for s in self.steps),
            "prompt_tokens": sum(s.prompt_tokens for s in self.steps),
            "completion_tokens": sum(s.completion_tokens for s in self.steps),
        }


def load_run(path: Path) -> RunSummary:
    events = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                events.append(json.loads(line))

    meta = next((e for e in events if e["type"] == "episode_start"), {})
    run = RunSummary(
        run_id=meta.get("run_id", path.stem),
        model=meta.get("model", "?"),
        strategy=meta.get("strategy", "?"),
        planned_steps=meta.get("steps", []),
    )

    index: dict[str, StepSummary] = {}

    def step(name: str) -> StepSummary:
        if name not in index:
            entry = StepSummary(step=name)
            index[name] = entry
            run.steps.append(entry)
        return index[name]

    for planned in run.planned_steps:
        step(planned)  # ensures skipped steps appear with status "?"

    for event in events:
        kind = event.get("type")
        name = event.get("step")
        if kind == "step_start" and name:
            step(name).agent_status = "..."
        elif kind == "llm_call" and name:
            entry = step(name)
            entry.calls += 1
            entry.prompt_tokens += event.get("prompt_tokens", 0) or 0
            entry.completion_tokens += event.get("completion_tokens", 0) or 0
        elif kind == "tool_call" and name:
            entry = step(name)
            entry.tools[event.get("tool", "?")] = entry.tools.get(event.get("tool", "?"), 0) + 1
        elif kind == "step_decision" and name and event.get("outcome") == "retry":
            step(name).retries += 1
        elif kind in ("done_without_edits", "tool_budget_exhausted", "budget_exhausted") and name:
            entry = step(name)
            entry.guards[kind] = entry.guards.get(kind, 0) + 1
        elif kind == "step_crashed" and name:
            step(name).agent_status = "crashed"
        elif kind == "step_scored" and name:
            entry = step(name)
            entry.scored = bool(event.get("scored_passed"))
            entry.tampered = event.get("tampered") or []
            entry.agent_status = event.get("agent_status", entry.agent_status)

    # Finalise statuses for steps that never scored.
    for entry in run.steps:
        if entry.scored is None:
            entry.scored = False
            if entry.agent_status in ("?", "..."):
                entry.agent_status = "skipped"
    return run


def load_runs(runs_dir: Path) -> list[RunSummary]:
    return [load_run(path) for path in sorted(Path(runs_dir).glob("*.jsonl"))]
