"""JSONL trajectory logging.

One line per event; the failure taxonomy and charts are built from these
later, so every LLM call, tool call and decision is recorded from the very
first run.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class TrajectoryLogger:
    def __init__(self, path: Path, meta: dict[str, Any]) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.meta = meta
        self.started = time.time()
        self._fh = self.path.open("a", encoding="utf-8", newline="\n")
        self.event("episode_start", **meta)

    def event(self, kind: str, **fields: Any) -> None:
        record = {
            "ts": round(time.time() - self.started, 3),
            "type": kind,
            **fields,
        }
        self._fh.write(json.dumps(record, default=str) + "\n")
        self._fh.flush()

    def close(self) -> None:
        self.event("episode_end")
        self._fh.close()
