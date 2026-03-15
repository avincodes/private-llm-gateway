"""Upstream LLM clients — first cut.

Just the mock for now, used by tests and the --mock-upstream CLI flag.
The outbox attribute records every request so eval tests can prove no
PII crossed the boundary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class MockUpstream:
    name: str = "mock"
    outbox: List[dict] = field(default_factory=list)

    def complete(self, model: str, messages: List[dict], **kwargs) -> str:
        self.outbox.append({"model": model, "messages": messages, "kwargs": kwargs})
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        return f"[mock reply to] {last_user}"


def build_upstream(kind: str):
    if kind.lower() == "mock":
        return MockUpstream()
    raise ValueError(f"Unknown upstream kind: {kind!r}")
