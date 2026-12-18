#!/usr/bin/env python
"""The guard-railed tool surface an agent may use inside a sandbox.

Every tool returns a plain string (or a small result object) so it can be
dropped straight into an LLM tool schema. Guard rails:

- Writes are restricted to the app code (`app/`); the tests folder is
  read-only by construction and never writable.
- Path traversal (`..`, absolute paths) is rejected.
- Output is capped so a runaway test log cannot blow up the model context.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from mini_milo.sandbox import ExecResult, Sandbox

MAX_OUTPUT_CHARS = 20_000
MAX_TEST_OUTPUT_CHARS = 4_000
WRITABLE_PREFIXES = ("app/",)


def _compact_test_output(output: str) -> str:
    """Keep the informative tail of a pytest run, not the whole traceback wall."""
    if len(output) <= MAX_TEST_OUTPUT_CHARS:
        return output
    head = output[:400]
    tail = output[-(MAX_TEST_OUTPUT_CHARS - 500) :]
    return f"{head}\n... [test output truncated] ...\n{tail}"


class ToolError(Exception):
    """Raised when the agent asks for something the guard rails forbid."""


def _clamp(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + f"\n... [truncated, {len(text)} chars total]"


def _safe_rel_path(path: str) -> str:
    cleaned = path.replace("\\", "/").lstrip("/")
    if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
        raise ToolError(f"unsafe path: {path!r}")
    return cleaned


def _is_writable(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in WRITABLE_PREFIXES)


@dataclass
class ToolReport:
    ok: bool
    output: str


class AgentTools:
    """Read/write/test/git tools bound to one Sandbox episode."""

    def __init__(self, sandbox: Sandbox) -> None:
        self.sandbox = sandbox

    # -- reading ---------------------------------------------------------------

    def read_file(self, path: str) -> ToolReport:
        rel = _safe_rel_path(path)
        result: ExecResult = self.sandbox.read_file(rel)
        if not result.ok:
            return ToolReport(False, _clamp(result.output or f"cannot read {rel}"))
        return ToolReport(True, _clamp(result.stdout))

    def list_dir(self, path: str = ".") -> ToolReport:
        rel = _safe_rel_path(path)
        target = f"/workspace/{rel}".rstrip("/") or "/workspace"
        result = self.sandbox.exec_shell(f"find {target} -maxdepth 2 | sort")
        return ToolReport(result.ok, _clamp(result.output))

    # -- writing -----------------------------------------------------------------

    def write_file(self, path: str, content: str) -> ToolReport:
        rel = _safe_rel_path(path)
        if not _is_writable(rel):
            raise ToolError(
                f"{rel!r} is not writable; only files under {'/'.join(WRITABLE_PREFIXES)} may be modified"
            )
        result = self.sandbox.write_file(rel, content)
        return ToolReport(result.ok, _clamp(result.output or f"wrote {rel}"))

    def apply_patch(self, patch: str) -> ToolReport:
        # Same guard rail as write_file: a patch may only touch app/ code.
        touched = re.findall(r"^diff --git a/(\S+) b/", patch, flags=re.MULTILINE)
        for path in touched:
            if not _is_writable(_safe_rel_path(path)):
                raise ToolError(f"patch touches {path!r}; only {'/'.join(WRITABLE_PREFIXES)} may be modified")
        result = self.sandbox.git_apply(patch)
        return ToolReport(result.ok, _clamp(result.output or "patch applied"))

    # -- testing -------------------------------------------------------------------

    def run_tests(self) -> ToolReport:
        """Run the visible test suite (base + earlier steps). Hidden tests are
        never present in the workspace during an episode.

        Output is compacted: the tail of a pytest run (short summary + the
        last failures) is what matters, and full tracebacks resent on every
        future LLM call are pure cost. Real CI systems truncate the same way.
        """
        result = self.sandbox.run_pytest()
        return ToolReport(result.ok, _compact_test_output(result.output))

    # -- git checkpoints -------------------------------------------------------------

    def git_commit(self, message: str) -> ToolReport:
        safe_message = message.replace('"', "'")[:200]
        result = self.sandbox.exec_shell(
            f"cd /workspace && git add -A && git commit -qm \"{safe_message}\" "
            "&& git log --oneline -1"
        )
        return ToolReport(result.ok, _clamp(result.output))

    def git_rollback(self) -> ToolReport:
        """Undo the last commit, keeping its changes out of the workspace."""
        result = self.sandbox.exec_shell(
            "cd /workspace && git reset --hard HEAD~1 && git log --oneline -1"
        )
        return ToolReport(result.ok, _clamp(result.output))

    def git_status(self) -> ToolReport:
        result = self.sandbox.exec_shell(
            "cd /workspace && git status --short && git log --oneline -5"
        )
        return ToolReport(result.ok, _clamp(result.output))
