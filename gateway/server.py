"""FastAPI entrypoint for the Private LLM Gateway.

Exposes an OpenAI-compatible ``POST /v1/chat/completions`` endpoint.
Clients can point any OpenAI-style SDK at this server and get
automatic PII substitution on the way out and placeholder reversal on
the way back, without changing a single line of client code beyond the
base URL.

Run it:

    python -m gateway.server --mock-upstream
    python -m gateway.server --upstream anthropic --model claude-3-5-sonnet-latest
"""

from __future__ import annotations

import argparse
import time
import uuid
from typing import List, Optional

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .config import GatewayConfig
from .detect import DetectorCascade, default_cascade
from .substitute import SubstitutionEngine
from .upstream import Upstream, build_upstream


# ---------------------------------------------------------------------------
# OpenAI-compatible request / response schemas (minimal subset)
# ---------------------------------------------------------------------------


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    stream: Optional[bool] = False


class ChatChoice(BaseModel):
    index: int
    message: ChatMessage
    finish_reason: str = "stop"


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[ChatChoice]
    usage: dict = Field(default_factory=lambda: {"prompt_tokens": 0,
                                                 "completion_tokens": 0,
                                                 "total_tokens": 0})


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------


def create_app(
    config: GatewayConfig | None = None,
    upstream: Upstream | None = None,
    cascade: DetectorCascade | None = None,
) -> FastAPI:
    """Build the FastAPI app.

    Exposed as a factory so tests can inject a ``MockUpstream`` and a
    custom detector cascade.
    """
    config = config or GatewayConfig.from_env()
    upstream = upstream or build_upstream(config.upstream)
    cascade = cascade or default_cascade(config.org_patterns)

    app = FastAPI(
        title="Private LLM Gateway",
        version="0.1.0",
        description=(
            "OpenAI-compatible proxy that obfuscates PII before forwarding "
            "prompts to a frontier LLM and reverses the substitution on the "
            "response."
        ),
    )

    # Attach for test introspection.
    app.state.upstream = upstream
    app.state.cascade = cascade
    app.state.config = config

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok", "upstream": upstream.name}

    @app.post("/v1/chat/completions", response_model=ChatCompletionResponse)
    def chat_completions(req: ChatCompletionRequest) -> ChatCompletionResponse:
        # One engine per request. The mapping dies with this function.
        engine = SubstitutionEngine()

        cleaned_messages: List[dict] = []
        for msg in req.messages:
            entities = cascade.detect(msg.content)
            cleaned = engine.substitute(msg.content, entities)
            cleaned_messages.append({"role": msg.role, "content": cleaned})

        raw_reply = upstream.complete(
            model=req.model,
            messages=cleaned_messages,
            temperature=req.temperature,
            max_tokens=req.max_tokens,
        )
        reply = engine.reverse(raw_reply)

        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid.uuid4().hex[:12]}",
            created=int(time.time()),
            model=req.model,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=reply),
                )
            ],
        )

    return app


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Private LLM Gateway")
    parser.add_argument("--upstream", default="mock",
                        choices=["mock", "anthropic", "openai"])
    parser.add_argument("--mock-upstream", action="store_true",
                        help="Shortcut for --upstream mock.")
    parser.add_argument("--model", default="gpt-4o-mini")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:  # pragma: no cover - CLI glue
    import uvicorn

    args = _parse_args(argv)
    upstream_kind = "mock" if args.mock_upstream else args.upstream
    config = GatewayConfig(
        upstream=upstream_kind,
        model=args.model,
        host=args.host,
        port=args.port,
    )
    app = create_app(config=config)
    uvicorn.run(app, host=config.host, port=config.port)


if __name__ == "__main__":  # pragma: no cover
    main()
