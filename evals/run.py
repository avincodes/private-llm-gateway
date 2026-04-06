"""Eval harness entry point.

Runs every case in ``evals/cases.py`` against a fresh mock upstream and
reports:

- ``leakage``: number of raw secret strings that appeared in the
  bytes sent to the upstream. This must always be zero.
- ``roundtrip``: whether the originally-expected strings survived the
  reverse pass back into the client-visible reply.

We exit non-zero if there are any leakage incidents or any round-trip
failures, so this file can be dropped into CI unchanged.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import List

from fastapi.testclient import TestClient

from gateway.config import GatewayConfig
from gateway.server import create_app
from gateway.upstream import MockUpstream

from .cases import CASES, EvalCase


@dataclass
class CaseResult:
    id: str
    leakage: int
    leaked_strings: List[str]
    roundtrip_ok: bool
    reply: str


def _upstream_text(upstream: MockUpstream) -> str:
    """Flatten everything the upstream saw into a single searchable blob."""
    return json.dumps(upstream.outbox)


def run_case(case: EvalCase) -> CaseResult:
    upstream = MockUpstream()
    app = create_app(config=GatewayConfig(upstream="mock"), upstream=upstream)
    client = TestClient(app)

    resp = client.post(
        "/v1/chat/completions",
        json={"model": "test-model", "messages": case.messages},
    )
    resp.raise_for_status()
    reply = resp.json()["choices"][0]["message"]["content"]

    blob = _upstream_text(upstream)
    leaked = [s for s in case.secrets if s and s in blob]
    roundtrip_ok = all(token in reply for token in case.expect_in_reply)

    return CaseResult(
        id=case.id,
        leakage=len(leaked),
        leaked_strings=leaked,
        roundtrip_ok=roundtrip_ok,
        reply=reply,
    )


def main() -> int:
    results = [run_case(c) for c in CASES]

    total = len(results)
    passed = sum(1 for r in results if r.leakage == 0 and r.roundtrip_ok)
    total_leaks = sum(r.leakage for r in results)

    for r in results:
        status = "ok" if (r.leakage == 0 and r.roundtrip_ok) else "FAIL"
        extra = ""
        if r.leakage:
            extra = f"  leaked={r.leaked_strings}"
        elif not r.roundtrip_ok:
            extra = f"  reply={r.reply!r}"
        print(f"[{status:>4}] {r.id:<32} leakage={r.leakage}  "
              f"roundtrip={'ok' if r.roundtrip_ok else 'FAIL'}{extra}")

    print()
    print(f"{passed} / {total} passed   leakage incidents: {total_leaks}")
    return 0 if passed == total and total_leaks == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
