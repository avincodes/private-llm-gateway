"""Runtime configuration for the gateway.

Kept deliberately small: the interesting policy lives in the detector
cascade, not in a settings object.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict


# A sensible starter pack of org-specific regex patterns. These are the
# kinds of things that Presidio will not catch for you because they are
# internal to your company. Override them on the command line or in
# code.
DEFAULT_ORG_PATTERNS: Dict[str, str] = {
    "ORG": r"\bProject [A-Z][A-Z0-9]+\b",
    # Internal URLs with or without a scheme, plus bare hostnames that
    # end in an internal-style TLD.
    "INTERNAL_URL": (
        r"(?:https?://)?[a-z0-9][a-z0-9.\-]*"
        r"\.(?:internal|corp|local)\b[^\s]*"
    ),
    "TICKET": r"\b(?:JIRA|TKT|ENG)-\d+\b",
}


@dataclass
class GatewayConfig:
    upstream: str = "mock"
    model: str = "gpt-4o-mini"
    host: str = "127.0.0.1"
    port: int = 8000
    org_patterns: Dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_ORG_PATTERNS)
    )

    @classmethod
    def from_env(cls) -> "GatewayConfig":
        return cls(
            upstream=os.environ.get("GATEWAY_UPSTREAM", "mock"),
            model=os.environ.get("GATEWAY_MODEL", "gpt-4o-mini"),
            host=os.environ.get("GATEWAY_HOST", "127.0.0.1"),
            port=int(os.environ.get("GATEWAY_PORT", "8000")),
        )
