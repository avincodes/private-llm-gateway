#!/usr/bin/env bash
# Start the gateway with `python -m gateway.server --mock-upstream` first.
set -euo pipefail

curl -s http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o-mini",
    "messages": [
      {"role": "user",
       "content": "Hi, I am Alice Chen (alice@acme.io). Summarise project BLUEJAY and ping JIRA-101."}
    ]
  }' | python -m json.tool
