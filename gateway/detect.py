"""Detection layer.

The detector interface is intentionally small so that users can plug in
their own detectors without touching the rest of the gateway. A detector
takes a string and returns a list of ``Entity`` records describing spans
to rewrite.

The default cascade is:

    1. PresidioDetector   — tries to use presidio-analyzer if installed,
                             otherwise a strong regex fallback for the
                             common PII types (EMAIL, PHONE, SSN,
                             CREDIT_CARD, PERSON).
    2. RegexDetector      — user-configurable patterns for
                             org-specific entities (project codenames,
                             internal URLs, ticket numbers, ...).
    3. Any custom detectors the user registered.

Detectors run in order; later detectors can extend but not replace
earlier hits. Overlapping spans are resolved in favour of the longest
match so that ``alice@acme.io`` is treated as one EMAIL rather than as
a PERSON followed by a domain.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, List, Protocol


@dataclass(frozen=True)
class Entity:
    """A detected span of text."""

    start: int
    end: int
    label: str  # e.g. "PERSON", "EMAIL", "ORG"
    text: str
    score: float = 1.0

    def overlaps(self, other: "Entity") -> bool:
        return not (self.end <= other.start or other.end <= self.start)


class Detector(Protocol):
    """Pluggable detector interface."""

    name: str

    def detect(self, text: str) -> List[Entity]:  # pragma: no cover - protocol
        ...


# ---------------------------------------------------------------------------
# Presidio-style detector (with a fallback when presidio is not installed)
# ---------------------------------------------------------------------------

_FALLBACK_PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    "PHONE": re.compile(
        r"(?:(?<!\d)(?:\+?\d{1,2}[\s\-])?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{4}(?!\d))"
    ),
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d[ \-]?){13,19}\b"),
    "IP_ADDRESS": re.compile(
        r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}"
        r"(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
    ),
    # Crude PERSON fallback: two capitalised words in a row. Deliberately
    # greedy — in a privacy tool, false positives are cheap (a capitalised
    # place name becomes a placeholder) but false negatives leak PII.
    # If you care about precision, install presidio + spaCy.
    "PERSON": re.compile(r"\b[A-Z][a-z]{2,} [A-Z][a-z]{2,}\b"),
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


class PresidioDetector:
    """Presidio-backed detector with a regex fallback.

    If ``presidio-analyzer`` is installed we delegate to it. Otherwise
    we run a bank of conservative regexes. The fallback is good enough
    to demo the substitution round-trip without a 400 MB spaCy install.
    """

    name = "presidio"

    def __init__(self) -> None:
        self._engine = None
        try:  # pragma: no cover - import guarded by env
            from presidio_analyzer import AnalyzerEngine  # type: ignore

            self._engine = AnalyzerEngine()
        except Exception:
            self._engine = None

    def detect(self, text: str) -> List[Entity]:
        if self._engine is not None:  # pragma: no cover - requires presidio
            results = self._engine.analyze(text=text, language="en")
            return [
                Entity(
                    start=r.start,
                    end=r.end,
                    label=r.entity_type,
                    text=text[r.start : r.end],
                    score=float(r.score),
                )
                for r in results
            ]
        return self._fallback(text)

    @staticmethod
    def _fallback(text: str) -> List[Entity]:
        hits: List[Entity] = []
        for label, pattern in _FALLBACK_PATTERNS.items():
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


# ---------------------------------------------------------------------------
# Regex detector for user-supplied org-specific entities
# ---------------------------------------------------------------------------


@dataclass
class RegexDetector:
    """Detector powered by a dict of ``label -> regex`` patterns.

    Typical use:

        RegexDetector({
            "ORG":       r"\\bProject [A-Z][A-Z0-9]+\\b",
            "INTERNAL":  r"https?://[a-z0-9.\\-]+\\.acme\\.internal[^\\s]*",
            "TICKET":    r"\\b(?:JIRA|TKT)-\\d+\\b",
        })
    """

    patterns: dict[str, str] = field(default_factory=dict)
    name: str = "regex"

    def __post_init__(self) -> None:
        self._compiled = {
            label: re.compile(pat) for label, pat in self.patterns.items()
        }

    def detect(self, text: str) -> List[Entity]:
        hits: List[Entity] = []
        for label, pattern in self._compiled.items():
            for m in pattern.finditer(text):
                hits.append(
                    Entity(
                        start=m.start(),
                        end=m.end(),
                        label=label,
                        text=m.group(0),
                        score=0.99,
                    )
                )
        return hits


# ---------------------------------------------------------------------------
# Cascade
# ---------------------------------------------------------------------------


class DetectorCascade:
    """Runs a list of detectors and merges their results.

    Overlapping entities are resolved in favour of the longest match,
    breaking ties by detector order (earlier detectors win). This keeps
    ``alice@acme.io`` as a single EMAIL instead of splitting it up.
    """

    def __init__(self, detectors: Iterable[Detector] | None = None) -> None:
        self.detectors: List[Detector] = list(detectors) if detectors else [
            PresidioDetector()
        ]

    def add(self, detector: Detector) -> None:
        self.detectors.append(detector)

    def detect(self, text: str) -> List[Entity]:
        raw: List[tuple[int, Entity]] = []
        for order, det in enumerate(self.detectors):
            for ent in det.detect(text):
                raw.append((order, ent))

        # Sort by length desc, then by detector order asc.
        raw.sort(key=lambda pair: (-(pair[1].end - pair[1].start), pair[0]))

        chosen: List[Entity] = []
        for _order, ent in raw:
            if any(ent.overlaps(c) for c in chosen):
                continue
            chosen.append(ent)

        chosen.sort(key=lambda e: e.start)
        return chosen


def default_cascade(regex_patterns: dict[str, str] | None = None) -> DetectorCascade:
    """Build the default detector cascade used by the server."""
    detectors: List[Detector] = [PresidioDetector()]
    if regex_patterns:
        detectors.append(RegexDetector(regex_patterns))
    return DetectorCascade(detectors)
