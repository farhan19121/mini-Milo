#!/usr/bin/env python
"""Build charts from trajectory JSONL files.

Usage (repository root):
    python src/mini_milo/analysis/charts.py            # all runs in runs/
    python src/mini_milo/analysis/charts.py --filter v3

Outputs PNGs into runs/charts/. Runs are grouped by (model, strategy);
each group's per-step hidden-test pass rate is averaged into one curve —
the shape of that curve is the headline of the whole project.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from mini_milo.analysis.summary import RunSummary, load_runs  # noqa: E402


def group_key(run: RunSummary) -> str:
    model = run.model.split("/")[-1]
    return f"{model} · strategy {run.strategy.upper()}"


def average_curves(runs: list[RunSummary]) -> dict[str, dict]:
    """Merge runs sharing a group key: per-step scored rate and token use."""
    grouped: dict[str, list[RunSummary]] = defaultdict(list)
    for run in runs:
        grouped[group_key(run)].append(run)

    curves = {}
    for key, group in grouped.items():
        step_names = group[0].planned_steps
        scored = {name: [] for name in step_names}
        prompt = {name: 0 for name in step_names}
        calls = {name: 0 for name in step_names}
        for run in group:
            for entry in run.steps:
                if entry.step in scored:
                    scored[entry.step].append(1 if entry.scored else 0)
                    prompt[entry.step] += entry.prompt_tokens
                    calls[entry.step] += entry.calls
        curves[key] = {
            "steps": step_names,
            "pass_rate": [
                sum(scored[n]) / len(scored[n]) if scored[n] else None for n in step_names
            ],
            "prompt_tokens": [prompt[n] for n in step_names],
            "calls": [calls[n] for n in step_names],
            "runs": [run.run_id for run in group],
        }
    return curves


def plot(curves: dict[str, dict], out_dir: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # --- chart 1: success rate against step number (the headline) ---
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, curve in curves.items():
        xs = [i + 1 for i, rate in enumerate(curve["pass_rate"]) if rate is not None]
        ys = [rate for rate in curve["pass_rate"] if rate is not None]
        if not xs:
            continue
        ax.plot(xs, ys, marker="o", linewidth=2, label=key)
    ax.set_xticks(range(1, 15))
    ax.set_xlabel("chain step (CR-01 ... CR-14)")
    ax.set_ylabel("hidden-test pass rate")
    ax.set_ylim(-0.05, 1.05)
    ax.set_yticks([0, 0.5, 1])
    ax.set_title("mini-MILO: does the agent survive the chain?")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    path = out_dir / "failure_curve.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    written.append(path)

    # --- chart 2: cost per step (prompt tokens) ---
    fig, ax = plt.subplots(figsize=(9, 5))
    width = 0.8 / max(len(curves), 1)
    for i, (key, curve) in enumerate(curves.items()):
        xs = [j + 1 + i * width for j in range(len(curve["steps"]))]
        ys = [t / 1000 for t in curve["prompt_tokens"]]
        ax.bar(xs, ys, width=width, label=key)
    ax.set_xticks(range(1, 15))
    ax.set_xlabel("chain step")
    ax.set_ylabel("prompt tokens (thousands)")
    ax.set_title("mini-MILO: cost per step (strategy A resends full history)")
    ax.grid(True, alpha=0.3, axis="y")
    ax.legend(fontsize=8)
    fig.tight_layout()
    path = out_dir / "cost_per_step.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    written.append(path)

    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", default="runs")
    parser.add_argument("--filter", default=None,
                        help="comma-separated substrings; a run matches if any "
                             "appears in its id")
    parser.add_argument("--include-stub", action="store_true",
                        help="include stub plumbing runs (not benchmark results)")
    args = parser.parse_args()

    runs = load_runs(Path(args.runs_dir))
    if not args.include_stub:
        runs = [r for r in runs if r.model != "stub"]
    if args.filter:
        patterns = [p.strip() for p in args.filter.split(",") if p.strip()]
        runs = [r for r in runs if any(p in r.run_id for p in patterns)]
    if not runs:
        print("no trajectories found")
        return 1

    curves = average_curves(runs)
    written = plot(curves, Path(args.runs_dir) / "charts")

    for key, curve in curves.items():
        rates = [r for r in curve["pass_rate"] if r is not None]
        print(f"{key}: runs={curve['runs']} pass_rate={rates}")
    for path in written:
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
