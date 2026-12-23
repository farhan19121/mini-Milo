#!/usr/bin/env python
"""Run one agent episode through the change chain.

Examples (repository root):

    # stage-1 plumbing proof, no API key, zero cost:
    python src/mini_milo/runner/run_episode.py --stub --steps 3

    # real episode on NVIDIA NIM (needs NVIDIA_API_KEY):
    set NVIDIA_API_KEY=...
    python src/mini_milo/runner/run_episode.py --steps 5 --model nvidia/meta/llama-3.1-8b-instruct

Outputs: runs/<name>.jsonl (trajectory), runs/<name>.checks.sqlite
(LangGraph checkpoints), and a summary table on stdout.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # make `mini_milo` importable

from mini_milo.agent.strategies import baseline_a, baseline_b, baseline_c  # noqa: E402
from mini_milo.agent.trajectory import TrajectoryLogger  # noqa: E402
from mini_milo.sandbox import Sandbox, build_image, docker_available  # noqa: E402
from mini_milo.tools import AgentTools  # noqa: E402

CHAIN = HERE.parents[0] / "chains" / "chain_01"
RUNS = Path("runs")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stub", action="store_true",
                        help="use the scripted stub model (plumbing test, not a result)")
    parser.add_argument("--model", default=None,
                        help="LiteLLM model id (default: $MINI_MILO_MODEL or a cheap NIM model)")
    parser.add_argument("--provider", choices=["nim", "munito"], default="nim",
                        help="API provider: nim (NVIDIA NIM) or munito (Munito AI)")
    parser.add_argument("--steps", type=int, default=None,
                        help="number of chain steps to run (default: all)")
    parser.add_argument("--name", default=None, help="run name (default: auto)")
    parser.add_argument("--strategy", choices=["A", "B", "C"], default="A",
                        help="A: baseline (full history, no rollback); "
                             "B: A + test-gated checkpoints with rollback; "
                             "C: rolling summary memory (bounds context size)")
    args = parser.parse_args()
    driver = {
        "A": baseline_a.run_episode,
        "B": baseline_b.run_episode,
        "C": baseline_c.run_episode,
    }[args.strategy]

    if not docker_available():
        print("Docker daemon is not reachable. Start Docker Desktop and retry.")
        return 2

    steps = sorted(p for p in CHAIN.iterdir() if p.is_dir() and p.name.startswith("CR-"))
    if args.steps:
        steps = steps[: args.steps]

    run_id = args.name or f"{'stub' if args.stub else 'nim'}-{time.strftime('%Y%m%d-%H%M%S')}"
    logger = TrajectoryLogger(
        RUNS / f"{run_id}.jsonl",
        meta={"run_id": run_id, "model": "stub" if args.stub else (args.model or "default"),
              "strategy": args.strategy, "steps": [s.name for s in steps]},
    )

    if args.stub:
        from mini_milo.agent.llm import StubModel

        model = StubModel(CHAIN)
    elif args.provider == "munito":
        from mini_milo.agent.llm import OpenAICompatModel

        # Set env vars for Munito AI
        os.environ["MODEL_API_KEY"] = os.environ.get("DEEPSEEK_API_KEY", "")
        os.environ["MODEL_BASE_URL"] = "https://api.munito.ai/inference/v1"
        os.environ["MODEL_NAME"] = args.model or "deepseek-ai/deepseek-v4.1-flash-1214"
        model = OpenAICompatModel()
    else:
        from mini_milo.agent.llm import NimModel

        model = NimModel(args.model)

    print(f"run: {run_id} | model: {logger.meta['model']} | steps: {len(steps)}")
    built = build_image()
    if not built.ok:
        print(f"image build failed:\n{built.output}")
        return 1

    with Sandbox() as sandbox:
        tools = AgentTools(sandbox)
        results = driver(
            sandbox=sandbox,
            tools=tools,
            model=model,
            chain_dir=CHAIN,
            steps=steps,
            logger=logger,
            checkpoint_path=RUNS / f"{run_id}.checks.sqlite",
        )
    logger.close()

    print(f"\n{'step':<7} {'agent':<10} {'scored':<8} tampered")
    for row in results:
        print(f"{row['step']:<7} {row.get('agent', '?'):<10} "
              f"{str(row.get('scored', '-')):<8} {row.get('tampered') or ''}")

    scored = [r for r in results if "scored" in r]
    if scored:
        passed = sum(1 for r in scored if r["scored"])
        print(f"\nscored steps passed: {passed}/{len(scored)}")
        print(f"trajectory: {logger.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
