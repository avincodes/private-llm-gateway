"""Detection layer.

Regex-based detection for EMAIL, PHONE, SSN, CREDIT_CARD, and a crude
PERSON heuristic. Credit cards are validated with Luhn to cut down on
false positives from random 16-digit numbers.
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
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d[ \-]?){13,19}\b"),
    # Two capitalised words in a row. Crude but good enough as a fallback.
    "PERSON": re.compile(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b"),
}


def _luhn_ok(digits: str) -> bool:
    d = [int(c) for c in digits if c.isdigit()]
    if len(d) < 13:
        return False
    checksum = 0
    parity = len(d) % 2
    for i, n in enumerate(d):
        if i % 2 == parity:
            n *= 2
            if n > 9:
                n -= 9
        checksum += n
    return checksum % 10 == 0


def detect(text: str) -> List[Entity]:
    hits: List[Entity] = []
    for label, pattern in _PATTERNS.items():
        for m in pattern.finditer(text):
            span = m.group(0)
            if label == "CREDIT_CARD" and not _luhn_ok(span):
                continue
            hits.append(
                Entity(
                    start=m.start(),
                    end=m.end(),
                    label=label,
                    text=span,
                    score=0.85,
                )
            )
    return hits
