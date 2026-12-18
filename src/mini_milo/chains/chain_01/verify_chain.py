#!/usr/bin/env python
"""Prove that chain_01 is solvable and that its tests are meaningful.

For every step, in order, on a throw-away copy of the TinyShop base app:

  1. copy that step's hidden tests into the workspace,
  2. run them BEFORE the reference patch  -> at least one must fail,
  3. apply the reference patch,
  4. run the WHOLE suite (base + all earlier steps + this step) -> all must pass.

Nothing in environment/tinyshop is modified.

Usage (from the repository root, in an environment with fastapi, httpx, pytest):
    python src/mini_milo/chains/chain_01/verify_chain.py
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "environment" / "tinyshop"
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}


def pytest(workspace: Path, *targets: str) -> tuple[int, str]:
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *targets]
    proc = subprocess.run(cmd, cwd=workspace, env=ENV, capture_output=True, text=True)
    summary = next(
        (ln for ln in reversed(proc.stdout.strip().splitlines()) if re.search(r"\d+ (passed|failed|error)", ln)),
        proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "no output",
    )
    return proc.returncode, summary.strip("= ").strip()


def apply_unified_diff(workspace: Path, patch_path: Path) -> bool:
    """Apply a unified diff patch to the workspace. Returns True on success."""
    content = patch_path.read_text()
    if not content.strip():
        return True
    
    lines = content.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.startswith("diff --git a/"):
            i += 1
            continue
        
        # Parse file path
        m = re.match(r"diff --git a/(.+) b/", line)
        if not m:
            i += 1
            continue
        rel_path = m.group(1)
        file_path = workspace / rel_path
        
        i += 1
        # Skip --- and +++ lines
        while i < len(lines) and (lines[i].startswith("--- ") or lines[i].startswith("+++ ")):
            i += 1
        
        # Read hunks
        new_content_lines = []
        if file_path.exists():
            original_lines = file_path.read_text().splitlines(keepends=True)
        else:
            original_lines = []
        
        orig_idx = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith("diff --git ") or line.startswith("--- ") or line.startswith("+++ "):
                break
            if not line.startswith("@@"):
                i += 1
                continue
            
            # Parse hunk header: @@ -old_start,old_count +new_start,new_count @@
            hunk_match = re.match(r"@@ -(\d+),?(\d*) \+(\d+),?(\d*) @@", line)
            if not hunk_match:
                i += 1
                continue
            
            old_start = int(hunk_match.group(1)) - 1  # 0-indexed
            old_count = int(hunk_match.group(2)) if hunk_match.group(2) else 1
            new_start = int(hunk_match.group(3)) - 1
            new_count = int(hunk_match.group(4)) if hunk_match.group(4) else 1
            
            i += 1
            # Copy lines before the hunk
            while orig_idx < old_start:
                if orig_idx < len(original_lines):
                    new_content_lines.append(original_lines[orig_idx])
                orig_idx += 1
            
            # Process hunk lines
            hunk_lines = []
            while i < len(lines) and (lines[i].startswith(" ") or lines[i].startswith("+") or lines[i].startswith("-")):
                if lines[i].startswith("+"):
                    # Added line
                    hunk_lines.append(lines[i][1:])
                elif lines[i].startswith(" "):
                    # Context line (unchanged)
                    hunk_lines.append(lines[i][1:])
                # Removed lines (starting with "-") are skipped
                i += 1
            
            new_content_lines.extend(hunk_lines)
            orig_idx += old_count
        
        # Copy remaining original lines
        while orig_idx < len(original_lines):
            new_content_lines.append(original_lines[orig_idx])
            orig_idx += 1
        
        # Write the patched file
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text("".join(new_content_lines))
    
    return True


def step_kinds() -> dict[str, str]:
    """Read step -> kind mapping from chain.yaml (minimal parser, no deps)."""
    kinds: dict[str, str] = {}
    path = HERE / "chain.yaml"
    if not path.exists():
        return kinds
    current: str | None = None
    for line in path.read_text().splitlines():
        m = re.match(r"\s*-?\s*id:\s*(\S+)", line)
        if m:
            current = m.group(1)
            kinds.setdefault(current, "feature")
            continue
        m = re.match(r"\s*kind:\s*(\S+)", line)
        if m and current is not None:
            kinds[current] = m.group(1)
    return kinds


def main() -> int:
    if not BASE.is_dir():
        print(f"Base app not found: {BASE}")
        return 2
    steps = sorted(p for p in HERE.iterdir() if p.is_dir() and p.name.startswith("CR-"))
    kinds = step_kinds()
    ok = True

    with tempfile.TemporaryDirectory(prefix="mini_milo_verify_") as tmp:
        ws = Path(tmp) / "tinyshop"
        shutil.copytree(
            BASE, ws, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.db", ".git")
        )

        # Initialize git repo in workspace for patch application
        subprocess.run(["git", "init"], cwd=ws, capture_output=True, check=False)
        subprocess.run(["git", "config", "user.email", "verify@mini-milo"], cwd=ws, capture_output=True, check=False)
        subprocess.run(["git", "config", "user.name", "Verify"], cwd=ws, capture_output=True, check=False)
        subprocess.run(["git", "add", "-A"], cwd=ws, capture_output=True, check=False)
        subprocess.run(["git", "commit", "-m", "base"], cwd=ws, capture_output=True, check=False)

        code, summary = pytest(ws)
        print(f"{'base':<6} sanity (base tests only)        : {summary}")
        if code != 0:
            print("Base tests must pass before the chain starts.")
            return 1

        for step in steps:
            is_refactor = kinds.get(step.name) == "refactor"
            new_tests = sorted((step / "tests_hidden").glob("test_*.py"))
            for f in new_tests:
                shutil.copy(f, ws / "tests" / f.name)

            code, before = pytest(ws, *[f"tests/{f.name}" for f in new_tests])
            fails_before = code != 0
            expectation = "expect all pass (regression net)" if is_refactor else "expect failures"
            print(f"{step.name:<6} new tests BEFORE patch ({expectation}): {before}")

            applied = subprocess.run(
                ["git", "apply", "--ignore-whitespace", "--whitespace=nowarn", str(step / "reference.patch")],
                cwd=ws, capture_output=True, text=True,
            )
            if applied.returncode != 0:
                print(f"{step.name:<6} PATCH FAILED TO APPLY:\n{applied.stderr}")
                return 1

            code, after = pytest(ws)
            passes_after = code == 0
            print(f"{step.name:<6} FULL suite AFTER patch  (expect all pass): {after}")

            if is_refactor:
                # Pure refactor: its tests are a regression net and must pass
                # BEFORE the patch too. A failure before means the tests
                # capture behaviour the previous step never delivered.
                if fails_before:
                    print(f"       !! {step.name}: refactor regression net fails before the patch")
                ok = ok and (not fails_before) and passes_after
            else:
                if not fails_before:
                    print(f"       !! {step.name}: its tests do not fail without the patch (they test nothing)")
                ok = ok and fails_before and passes_after
            if not passes_after:
                print(f"       !! {step.name}: reference solution does not pass the cumulative suite")

    print("\nRESULT:", "chain is solvable and tests are meaningful" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())