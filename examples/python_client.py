"""Minimal Python client example for the Private LLM Gateway.

Start the gateway first:

    python -m gateway.server --mock-upstream

Then run this file:

    python examples/python_client.py
"""

from __future__ import annotations

import httpx


def main() -> None:
    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {
                "role": "user",
                "content": (
                    "Hi, I am Alice Chen (alice@acme.io). "
                    "Please summarise Project BLUEJAY status and ping JIRA-101."
                ),
            }
        ],
    }

    resp = httpx.post(
        "http://localhost:8000/v1/chat/completions",
        json=payload,
        timeout=30.0,
    )
    resp.raise_for_status()
    data = resp.json()
    print(data["choices"][0]["message"]["content"])


if __name__ == "__main__":
    main()
