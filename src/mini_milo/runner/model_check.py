#!/usr/bin/env python
"""Vet a NIM model before spending a full episode on it.

Measures, for a given LiteLLM/NIM model id:
  - latency per call (seconds)
  - throughput (completion tokens / second)
  - protocol adherence: can it follow our one-JSON-object-per-turn format?

Usage:
    set NVIDIA_API_KEY=...
    python src/mini_milo/runner/model_check.py nvidia/nemotron-3-ultra-550b-a55b
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from mini_milo.agent.graph import SYSTEM_PROMPT  # noqa: E402
from mini_milo.agent.llm import NimModel, parse_action  # noqa: E402

# A realistic slice of an agent conversation, so we measure the real thing.
REALISTIC_MESSAGES = [
    {
        "role": "user",
        "content": (
            "NEW CHANGE REQUEST CR-01. Implement it now.\n\n"
            "# CR-01: Product filters\n"
            "GET /products must support filters active, category, min_price, "
            "max_price...\n\n"
            "Read the code, make the changes, run the visible tests, then "
            "finish. STEP: CR-01"
        ),
    },
    {"role": "assistant", "content": "PLAN: read the routes, then edit them."},
]

PROTOCOL_PROMPT = (
    "You are mid-task. You have decided to read the file app/main.py. "
    "Respond with exactly one JSON object."
)


def timed_chat(model: NimModel, messages: list[dict], max_tokens: int) -> dict:
    start = time.perf_counter()
    reply = model.chat(messages, max_tokens=max_tokens)
    elapsed = time.perf_counter() - start
    tokens = reply.completion_tokens or 1
    return {
        "latency": elapsed,
        "completion_tokens": reply.completion_tokens,
        "tokens_per_sec": tokens / elapsed,
        "text": reply.text,
    }


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    model_id = sys.argv[1]
    model = NimModel(model_id)
    print(f"checking model: {model_id}\n")

    # 1. Warm-up (excludes cold-start from the measurements).
    warm = timed_chat(model, [{"role": "user", "content": "Say ok"}], 16)
    print(f"warm-up: {warm['latency']:.1f}s (excluded)\n")

    # 2. Realistic agent turn.
    real = timed_chat(
        model,
        [{"role": "system", "content": SYSTEM_PROMPT}, *REALISTIC_MESSAGES],
        800,
    )
    print(
        f"agent turn : latency={real['latency']:.1f}s  "
        f"completion={real['completion_tokens']} tok  "
        f"speed={real['tokens_per_sec']:.1f} tok/s"
    )

    # 3. Protocol adherence: one JSON object, parseable by our parser.
    proto = timed_chat(
        model,
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": PROTOCOL_PROMPT},
        ],
        200,
    )
    action = parse_action(proto["text"])
    ok = action is not None and action.get("action") in ("tool", "done")
    print(
        f"protocol   : latency={proto['latency']:.1f}s  "
        f"speed={proto['tokens_per_sec']:.1f} tok/s  parse={'OK' if ok else 'FAIL'}"
    )
    if not ok:
        print(f"  raw reply: {proto['text'][:300]!r}")
    else:
        print(f"  parsed   : {action}")

    verdict = real["latency"] < 120 and real["tokens_per_sec"] > 5 and ok
    print(f"\nVERDICT: {'usable' if verdict else 'TOO SLOW / UNRELIABLE'}")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
