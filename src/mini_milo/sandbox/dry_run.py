#!/usr/bin/env python
"""Day-1 acceptance test: prove the Docker sandbox reproduces the chain result.

For every step CR-01 .. CR-14, on a FRESH container built from the pristine
TinyShop image:

  1. apply that step's reference patch plus every earlier patch (the patches
     are sequential, exactly like an agent carrying its own work forward),
  2. score with the cumulative hidden tests (CR-01 .. CR-N),
  3. expect the full suite to pass and no tampering.

If this ends green, the sandbox is proven correct with zero API cost; when the
agent arrives, the only unknown left is the agent itself.

Usage (repository root, Docker running):
    python src/mini_milo/sandbox/dry_run.py
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # make `mini_milo` importable

from mini_milo.sandbox import (  # noqa: E402
    IMAGE,
    Sandbox,
    build_image,
    docker_available,
)

CHAIN = HERE.parents[0] / "chains" / "chain_01"


def main() -> int:
    # Live progress matters when this runs for 30+ minutes.
    print = functools.partial(print, flush=True)  # type: ignore[assignment]
    if not docker_available():
        print("Docker daemon is not reachable. Start Docker Desktop and retry.")
        return 2

    print("Building sandbox image (cached after the first build) ...")
    built = build_image()
    if not built.ok:
        print(f"IMAGE BUILD FAILED:\n{built.output}")
        return 1
    print(f"image: {IMAGE}")

    steps = sorted(p for p in CHAIN.iterdir() if p.is_dir() and p.name.startswith("CR-"))
    ok = True

    for index, step in enumerate(steps):
        earlier = steps[: index + 1]
        with Sandbox() as sandbox:
            # 1. apply reference patches in order
            applied_ok = True
            for earlier_step in earlier:
                patch = (earlier_step / "reference.patch").read_text(encoding="utf-8")
                result = sandbox.git_apply(patch)
                if not result.ok:
                    print(f"{step.name:<6} PATCH FAILED ({earlier_step.name}): {result.output}")
                    applied_ok = False
                    break
            if not applied_ok:
                ok = False
                continue

            # 2. cumulative scoring with hidden tests of steps 1..N
            hidden_dirs = [s / "tests_hidden" for s in earlier]
            score = sandbox.score(hidden_dirs)

        summary = score.output.splitlines()[-1] if score.output else "no output"
        status = "PASS" if score.passed else "FAIL"
        print(f"{step.name:<6} sandbox replay + score: {status:<4} ({summary})")
        if not score.passed:
            ok = False
            if score.tampered:
                print(f"       !! tampered tests: {score.tampered}")
            print("       " + "\n       ".join(score.output.splitlines()[-10:]))

    print("\nRESULT:", "sandbox reproduces the chain (14/14 steps)" if ok else "SANDBOX PROBLEMS FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
