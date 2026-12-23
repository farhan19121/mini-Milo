"""The model layer: one interface, multiple implementations.

- OpenAICompatModel: real LLM calls through LiteLLM against any
  OpenAI-compatible endpoint (NVIDIA NIM, Munito AI, etc.). The key and
  base URL come from env vars.
- NimModel: legacy wrapper for NVIDIA NIM (kept for backward compat).
- StubModel: stage-1 plumbing test. A scripted "oracle" that applies the
  step's reference patch through the same protocol a real model must use.
  It proves graph wiring, tool execution, scoring and logging with zero API
  cost. It is NOT a benchmark result — runs using it are labelled "stub".
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class LLMReply:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class OpenAICompatModel:
    """Real model via LiteLLM, talking to any OpenAI-compatible endpoint.

    Works with NVIDIA NIM, Munito AI, or any provider that exposes an
    OpenAI-compatible /chat/completions endpoint.

    Environment variables:
      MODEL_API_KEY: the API key (required)
      MODEL_BASE_URL: the base URL (required)
      MODEL_NAME: the model identifier (can also be passed to __init__)
    """

    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.environ.get("MODEL_NAME", "")
        self.base_url = os.environ.get("MODEL_BASE_URL", "")
        self.api_key = os.environ.get("MODEL_API_KEY", "")

        if not self.model or not self.base_url or not self.api_key:
            raise ValueError(
                "OpenAICompatModel requires MODEL_API_KEY, MODEL_BASE_URL, "
                "and MODEL_NAME environment variables (or model passed to __init__)"
            )

    def chat(self, messages: list[dict], max_tokens: int = 4000) -> LLMReply:
        import time

        import litellm  # imported lazily so stub runs need no extras

        # Transient API errors must not kill an episode. Retry with
        # increasing backoff before giving up.
        last_error: Exception | None = None
        for attempt in range(5):
            try:
                response = litellm.completion(
                    model=f"openai/{self.model}",
                    messages=messages,
                    max_tokens=max_tokens,
                    api_base=self.base_url,
                    api_key=self.api_key,
                    timeout=180,
                    num_retries=2,
                )
                usage = getattr(response, "usage", None)
                return LLMReply(
                    text=response.choices[0].message.content or "",
                    prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                    completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                )
            except Exception as exc:  # noqa: BLE001 - retry anything transient
                last_error = exc
                if attempt < 4:
                    time.sleep(5 * (attempt + 1))  # 5s, 10s, 15s, 20s
        raise last_error  # type: ignore[misc]


class NimModel(OpenAICompatModel):
    """Legacy wrapper for NVIDIA NIM (kept for backward compat)."""

    DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
    DEFAULT_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"

    def __init__(self, model: str | None = None) -> None:
        # Set env vars so the parent class can read them
        os.environ.setdefault("NVIDIA_API_KEY", os.environ.get("NVIDIA_API_KEY", ""))
        os.environ.setdefault("MODEL_API_KEY", os.environ.get("NVIDIA_API_KEY", ""))
        os.environ.setdefault("MODEL_BASE_URL", os.environ.get("NVIDIA_BASE_URL", self.DEFAULT_BASE_URL))
        os.environ.setdefault("MODEL_NAME", model or os.environ.get("MINI_MILO_MODEL", self.DEFAULT_MODEL))
        super().__init__(model=model)


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def _json_candidates(text: str) -> list[str]:
    candidates: list[str] = []
    candidates.extend(match.strip() for match in _FENCE_RE.findall(text))
    start = text.find("{")
    while start != -1:
        depth = 0
        for end in range(start, len(text)):
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start : end + 1])
                    break
        start = text.find("{", start + 1)
    return candidates


def parse_action(text: str) -> dict | None:
    """The first JSON action object in a model reply, or None."""
    for candidate in _json_candidates(text):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and "action" in parsed:
            return parsed
    return None


def parse_actions(text: str) -> list[dict]:
    """All JSON action objects in a model reply, in order.

    Models frequently batch several actions per turn; dropping all but the
    first silently truncated their intent (measured: this single harness bug
    caused most early 'failures'). Execute the whole batch instead.
    """
    actions: list[dict] = []
    seen: set[str] = set()
    for candidate in _json_candidates(text):
        if candidate in seen:
            continue  # a fenced block is also found by the brace scan
        seen.add(candidate)
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and "action" in parsed:
            actions.append(parsed)
    return actions


class StubModel:
    """Scripted oracle for plumbing tests: applies the current step's
    reference patch via the normal action protocol, then says done."""

    def __init__(self, chain_dir: Path) -> None:
        self.chain_dir = Path(chain_dir)

    def chat(self, messages: list[dict], max_tokens: int = 4000) -> LLMReply:
        # The plan node's prompt is distinctive; answer it with a plan, not a
        # tool call (tools do not execute during planning).
        if messages and str(messages[-1].get("content", "")).startswith(
            "Before touching code"
        ):
            return LLMReply(
                '{"action": "done", "summary": "PLAN: read spec, apply the '
                'change, run the visible tests."}'
            )

        last_step_idx = max(
            (
                i
                for i, m in enumerate(messages)
                if m.get("role") == "user" and "STEP:" in (m.get("content") or "")
            ),
            default=None,
        )
        if last_step_idx is None:
            return LLMReply('{"action": "done", "summary": "no step marker"}')

        match = re.search(r"STEP:\s*(CR-\d+)", messages[last_step_idx]["content"])
        if match is None:
            return LLMReply('{"action": "done", "summary": "unparseable step"}')
        step_id = match.group(1)

        later = messages[last_step_idx + 1 :]
        already_applied = any(
            m.get("role") == "assistant"
            and "apply_patch" in (m.get("content") or "")
            for m in later
        )
        if already_applied:
            return LLMReply('{"action": "done", "summary": "patch applied"}')

        patch = (self.chain_dir / step_id / "reference.patch").read_text(
            encoding="utf-8"
        )
        action = {"action": "tool", "tool": "apply_patch", "args": {"patch": patch}}
        return LLMReply(json.dumps(action))
