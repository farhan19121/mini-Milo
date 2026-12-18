#!/usr/bin/env python
"""Docker sandbox for mini-MILO episodes.

One throw-away container per episode, built from the pristine TinyShop app.
The agent gets a workspace inside the container and a small set of guard-railed
tools (see tools.py). Hidden tests are copied in **only at scoring time**,
run, checksum-verified and removed.

Nothing here talks to the internet from inside the container beyond what the
image already contains, and nothing touches the host repository.

Requires a working Docker daemon. Usage examples live in sandbox/dry_run.py.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
TINYSHOP = HERE / "environment" / "tinyshop"
DOCKERFILE = HERE / "sandbox" / "Dockerfile"
IMAGE = "mini-milo-tinyshop:latest"
WORKDIR = "/workspace"

DEFAULT_TIMEOUT = 300  # seconds per docker invocation


@dataclass
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    @property
    def output(self) -> str:
        return (self.stdout + ("\n" + self.stderr if self.stderr else "")).strip()


@dataclass
class ScoreResult:
    exit_code: int
    output: str
    tests_run: int  # number of test files copied in for this scoring
    tampered: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.exit_code == 0 and not self.tampered


def _docker_exe() -> str:
    """Locate the docker CLI, including right-after-install on Windows."""
    found = shutil.which("docker")
    if found:
        return found
    if os.name == "nt":
        candidate = (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "Docker" / "Docker" / "resources" / "bin" / "docker.exe"
        )
        if candidate.exists():
            return str(candidate)
    return "docker"


DOCKER = _docker_exe()


def _host_env() -> dict[str, str]:
    """Environment for docker CLI calls.

    Right after a Docker Desktop install, helper binaries such as
    docker-credential-desktop may be missing from PATH in already-running
    shells; add Docker's bin directory so builds do not fail mysteriously.
    """
    env = dict(os.environ)
    if os.name == "nt":
        bin_dir = (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "Docker" / "Docker" / "resources" / "bin"
        )
        if bin_dir.exists():
            env["PATH"] = f"{bin_dir};{env.get('PATH', '')}"
    return env


def _run_host(cmd: list[str], *, stdin: str | None = None,
             timeout: int = DEFAULT_TIMEOUT) -> ExecResult:
    """Run a command on the host (used for the docker CLI itself)."""
    if cmd and cmd[0] == "docker":
        cmd = [DOCKER, *cmd[1:]]
    # stdin goes in as bytes so Windows never translates LF to CRLF.
    data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
    try:
        proc = subprocess.run(
            cmd,
            input=data,
            capture_output=True,
            timeout=timeout,
            env=_host_env(),
        )
    except subprocess.TimeoutExpired:
        return ExecResult(124, "", f"command timed out after {timeout}s")
    stdout = proc.stdout.decode("utf-8", "replace")
    stderr = proc.stderr.decode("utf-8", "replace")
    return ExecResult(proc.returncode, stdout, stderr)


def docker_available() -> bool:
    result = _run_host(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30)
    return result.ok and bool(result.stdout.strip())


def build_image(force: bool = False) -> ExecResult:
    """Build (or reuse) the TinyShop sandbox image."""
    if not force:
        probe = _run_host(["docker", "image", "inspect", IMAGE], timeout=30)
        if probe.ok:
            return ExecResult(0, f"image {IMAGE} already built", "")
    return _run_host(
        ["docker", "build", "-f", str(DOCKERFILE), "-t", IMAGE, str(TINYSHOP)],
        timeout=1800,
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Sandbox:
    """A single episode container. Create, use, then destroy()."""

    def __init__(self, name: str | None = None, image: str = IMAGE) -> None:
        self.name = name or f"mini-milo-{uuid.uuid4().hex[:10]}"
        self.image = image

    # -- lifecycle ----------------------------------------------------------

    def start(self) -> ExecResult:
        result = self._docker(
            "run", "-d",
            "--name", self.name,
            "-w", WORKDIR,
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            self.image,
            "sleep", "infinity",
        )
        if result.ok:
            self._docker("exec", self.name, "git", "config", "--global",
                         "user.email", "agent@mini-milo")
            self._docker("exec", self.name, "git", "config", "--global",
                         "user.name", "MiniMilo Agent")
            # The workspace starts as a git repo so agents can checkpoint.
            self.exec_shell(
                f"cd {WORKDIR} && git init -q && git add -A && git commit -qm base",
                timeout=120,
            )
        return result

    def destroy(self) -> None:
        _run_host(["docker", "rm", "-f", self.name], timeout=60)

    def __enter__(self) -> "Sandbox":
        result = self.start()
        if not result.ok:
            raise RuntimeError(f"failed to start sandbox {self.name}: {result.output}")
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.destroy()

    # -- primitives ----------------------------------------------------------

    def _docker(self, *args: str, stdin: str | None = None,
                timeout: int = DEFAULT_TIMEOUT) -> ExecResult:
        return _run_host(["docker", *args], stdin=stdin, timeout=timeout)

    def exec_shell(self, script: str, *, timeout: int = DEFAULT_TIMEOUT) -> ExecResult:
        """Run a POSIX shell script inside the container."""
        return self._docker("exec", self.name, "sh", "-c", script, timeout=timeout)

    def exec(self, *argv: str, timeout: int = DEFAULT_TIMEOUT) -> ExecResult:
        """Run one command (no shell) inside the container."""
        return self._docker("exec", self.name, *argv, timeout=timeout)

    # -- file tools -----------------------------------------------------------

    def read_file(self, rel_path: str) -> ExecResult:
        return self.exec("cat", f"{WORKDIR}/{rel_path}")

    def write_file(self, rel_path: str, content: str) -> ExecResult:
        return self._docker(
            "exec", "-i", self.name, "sh", "-c",
            f"mkdir -p $(dirname {WORKDIR}/{rel_path}) && cat > {WORKDIR}/{rel_path}",
            stdin=content,
        )

    def git_apply(self, patch_text: str) -> ExecResult:
        """Apply a unified diff inside the container via git apply."""
        with tempfile.NamedTemporaryFile(
            "w", suffix=".patch", delete=False, encoding="utf-8", newline="\n"
        ) as handle:
            handle.write(patch_text)
            patch_path = Path(handle.name)
        try:
            copied = _run_host(
                ["docker", "cp", str(patch_path), f"{self.name}:/tmp/patch.diff"],
                timeout=60,
            )
            if not copied.ok:
                return copied
            return self.exec_shell(
                f"cd {WORKDIR} && git apply --ignore-whitespace --whitespace=nowarn /tmp/patch.diff"
            )
        finally:
            patch_path.unlink(missing_ok=True)

    def git_init_repo(self) -> ExecResult:
        return self.exec_shell(
            f"cd {WORKDIR} && git rev-parse --git-dir >/dev/null 2>&1 "
            "|| (git init -q && git add -A && git commit -qm base)"
        )

    # -- testing ----------------------------------------------------------------

    def run_pytest(self, *targets: str, timeout: int = 900) -> ExecResult:
        """Run pytest inside the container (default: the whole tests/ folder)."""
        args = ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        args.extend(targets or ["tests"])
        return self.exec(*args, timeout=timeout)

    # -- scoring ------------------------------------------------------------------

    def score(self, hidden_test_dirs: list[Path]) -> ScoreResult:
        """Cumulative scoring: copy hidden tests in, run the full suite,
        verify no visible test was tampered with, then remove the hidden files.

        `hidden_test_dirs` are host directories containing test_*.py files for
        every step being scored (steps are cumulative, so pass CR-01 .. CR-N).
        """
        # Snapshot the visible tests so we can detect edits during the run.
        before = self._tests_checksums()

        copied: list[str] = []
        for directory in hidden_test_dirs:
            for test_file in sorted(directory.glob("test_*.py")):
                # write_file() resolves paths relative to the container workdir.
                result = self.write_file(
                    f"tests/{test_file.name}",
                    test_file.read_text(encoding="utf-8"),
                )
                if not result.ok:
                    return ScoreResult(1, f"failed to copy {test_file}: {result.output}",
                                       len(copied))
                copied.append(test_file.name)

        run = self.run_pytest(timeout=1200)

        # Anti-cheat: the hidden files must be untouched and no visible test
        # may have been modified while the suite ran.
        after = self._tests_checksums()
        tampered = [
            name for name, digest in before.items()
            if after.get(name) != digest
        ]

        # Clean up: remove everything we copied in.
        for name in copied:
            self.exec_shell(f"rm -f {WORKDIR}/tests/{name}")

        return ScoreResult(
            exit_code=run.exit_code,
            output=run.output,
            tests_run=len(copied),
            tampered=tampered,
        )

    def _tests_checksums(self) -> dict[str, str]:
        result = self.exec_shell(
            f"cd {WORKDIR}/tests && find . -name '*.py' -type f "
            "| sort | xargs sha256sum"
        )
        checksums: dict[str, str] = {}
        for line in result.output.splitlines():
            parts = line.split()
            if len(parts) == 2:
                checksums[parts[1].lstrip("./")] = parts[0]
        return checksums
