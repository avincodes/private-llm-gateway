"""Reversible substitution engine.

Given a piece of text and a set of ``Entity`` spans, the engine rewrites
each span with a stable placeholder of the form ``<LABEL_N>`` and
remembers the mapping so that the same engine can later reverse the
process on an upstream response.

Key properties:

- **Per-request, in-memory only.** The mapping lives as long as the
  engine instance. The gateway server constructs a fresh engine for
  every HTTP request and drops it on return.
- **Consistent.** The same underlying text gets the same placeholder
  within a request, even across multiple calls to ``substitute`` (think
  multi-turn conversations). The test suite enforces this.
- **Deterministic within an engine.** Placeholders are numbered by
  first-seen order so the transformed text is stable for a given
  detector output.
- **Safe on reverse.** Reversal walks the mapping in decreasing
  placeholder-length order so that ``<PERSON_10>`` is replaced before
  ``<PERSON_1>``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .detect import Entity


@dataclass
class SubstitutionEngine:
    """Holds the per-request placeholder <-> original mapping."""

    # placeholder -> original text
    _forward: Dict[str, str] = field(default_factory=dict)
    # original text -> placeholder (for consistency)
    _reverse: Dict[str, str] = field(default_factory=dict)
    # per-label counters
    _counters: Dict[str, int] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Forward pass: text -> cleaned text
    # ------------------------------------------------------------------

    def substitute(self, text: str, entities: List[Entity]) -> str:
        """Rewrite ``text`` by replacing each entity with a placeholder.

        Entities may come in any order; we sort by start offset and
        rebuild the string in a single pass.
        """
        if not entities:
            return text

        ents = sorted(entities, key=lambda e: e.start)
        out: List[str] = []
        cursor = 0
        for ent in ents:
            if ent.start < cursor:
                # Overlap slipped through detection; skip the later one.
                continue
            out.append(text[cursor : ent.start])
            out.append(self._placeholder_for(ent))
            cursor = ent.end
        out.append(text[cursor:])
        return "".join(out)

    def _placeholder_for(self, ent: Entity) -> str:
        """Return a stable placeholder for ``ent``.

        Identical spans (by exact text match) collapse to the same
        placeholder so the model can reason about identity.
        """
        key = ent.text
        existing = self._reverse.get(key)
        if existing is not None:
            return existing

        label = ent.label.upper()
        self._counters[label] = self._counters.get(label, 0) + 1
        placeholder = f"<{label}_{self._counters[label]}>"
        self._forward[placeholder] = ent.text
        self._reverse[key] = placeholder
        return placeholder

    # ------------------------------------------------------------------
    # Reverse pass: cleaned text -> original
    # ------------------------------------------------------------------

    def reverse(self, text: str) -> str:
        """Replace any placeholders in ``text`` with their originals.

        Walked in decreasing placeholder-length order so that numeric
        suffixes do not collide (``<PERSON_10>`` before ``<PERSON_1>``).
        """
        if not self._forward:
            return text

        keys = sorted(self._forward.keys(), key=len, reverse=True)
        for placeholder in keys:
            if placeholder in text:
                text = text.replace(placeholder, self._forward[placeholder])
        return text

    # ------------------------------------------------------------------
    # Introspection helpers
    # ------------------------------------------------------------------

    @property
    def mapping(self) -> Dict[str, str]:
        """Read-only view of the placeholder -> original mapping."""
        return dict(self._forward)

    def __len__(self) -> int:
        return len(self._forward)
