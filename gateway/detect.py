"""Detection layer — first pass.

Just regexes for EMAIL and PHONE for now. Will grow into a proper
cascade later.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Entity:
    start: int
    end: int
    label: str
    text: str
    score: float = 1.0


_PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    "PHONE": re.compile(
        r"(?:(?<!\d)(?:\+?\d{1,2}[\s\-])?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{4}(?!\d))"
    ),
}


def detect(text: str) -> List[Entity]:
    hits: List[Entity] = []
    for label, pattern in _PATTERNS.items():
        for m in pattern.finditer(text):
            hits.append(
                Entity(
                    start=m.start(),
                    end=m.end(),
                    label=label,
                    text=m.group(0),
                )
            )
    return hits
