"""Pluggable upstream LLM clients.

An upstream client takes an OpenAI-style chat completion request and
returns the model's reply as a string. Concrete implementations:

- ``MockUpstream`` — zero-dependency echo server used for tests and
  the ``--mock-upstream`` CLI flag. Also exposes an ``outbox`` list so
  eval tests can assert on what was actually sent upstream.
- ``AnthropicUpstream`` — real Anthropic messages API, loaded lazily so
  the import is optional.
- ``OpenAIUpstream`` — real OpenAI chat completions API, also lazy.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Protocol


class Upstream(Protocol):
    name: str

    def complete(
        self, model: str, messages: List[dict], **kwargs
    ) -> str:  # pragma: no cover - protocol
        ...


@dataclass
class MockUpstream:
    """Echoes back what it received, prefixed with a tag.

    The ``outbox`` attribute records every request that was sent so the
    eval harness can prove that PII never crossed the boundary.
    """

    name: str = "mock"
    outbox: List[dict] = field(default_factory=list)

    def complete(self, model: str, messages: List[dict], **kwargs) -> str:
        self.outbox.append({"model": model, "messages": messages, "kwargs": kwargs})
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        # Pretend to be a helpful assistant: echo the (already obfuscated)
        # prompt back with a canned prefix. The reverse pass will swap
        # placeholders for real values before the client sees this.
        return f"[mock reply to] {last_user}"


class AnthropicUpstream:  # pragma: no cover - requires network + keys
    name = "anthropic"

    def __init__(self, api_key: str | None = None) -> None:
        try:
            import anthropic  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "anthropic package is not installed. "
                "Install with `pip install private-llm-gateway[anthropic]`."
            ) from exc
        self._client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY")
        )

    def complete(self, model: str, messages: List[dict], **kwargs) -> str:
        # Anthropic splits system from the rest.
        system = next(
            (m["content"] for m in messages if m.get("role") == "system"), None
        )
        convo = [m for m in messages if m.get("role") != "system"]
        resp = self._client.messages.create(
            model=model,
            system=system or "",
            messages=convo,
            max_tokens=kwargs.get("max_tokens", 1024),
        )
        parts = [block.text for block in resp.content if getattr(block, "text", None)]
        return "".join(parts)


class OpenAIUpstream:  # pragma: no cover - requires network + keys
    name = "openai"

    def __init__(self, api_key: str | None = None) -> None:
        try:
            from openai import OpenAI  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "openai package is not installed. "
                "Install with `pip install private-llm-gateway[openai]`."
            ) from exc
        self._client = OpenAI(api_key=api_key or os.environ.get("OPENAI_API_KEY"))

    def complete(self, model: str, messages: List[dict], **kwargs) -> str:
        resp = self._client.chat.completions.create(
            model=model, messages=messages, **kwargs
        )
        return resp.choices[0].message.content or ""


def build_upstream(kind: str) -> Upstream:
    """Factory used by the server and CLI."""
    kind = kind.lower()
    if kind == "mock":
        return MockUpstream()
    if kind == "anthropic":
        return AnthropicUpstream()
    if kind == "openai":
        return OpenAIUpstream()
    raise ValueError(f"Unknown upstream kind: {kind!r}")
