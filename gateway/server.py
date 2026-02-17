"""FastAPI entrypoint for the Private LLM Gateway (skeleton)."""

from __future__ import annotations

from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="Private LLM Gateway", version="0.0.1")

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
