"""Reversible substitution engine.

Given some text and a set of Entity spans, rewrite each span with a
stable <LABEL_N> placeholder and remember the mapping so we can reverse
the process on an upstream response.

Per-request, in-memory only. Identical spans collapse to the same
placeholder so the model can reason about identity across a prompt.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .detect import Entity


@dataclass
class SubstitutionEngine:
    _forward: Dict[str, str] = field(default_factory=dict)
    _reverse: Dict[str, str] = field(default_factory=dict)
    _counters: Dict[str, int] = field(default_factory=dict)

    def substitute(self, text: str, entities: List[Entity]) -> str:
        if not entities:
            return text
        ents = sorted(entities, key=lambda e: e.start)
        out: List[str] = []
        cursor = 0
        for ent in ents:
            if ent.start < cursor:
                continue
            out.append(text[cursor : ent.start])
            out.append(self._placeholder_for(ent))
            cursor = ent.end
        out.append(text[cursor:])
        return "".join(out)

    def _placeholder_for(self, ent: Entity) -> str:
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

    def reverse(self, text: str) -> str:
        if not self._forward:
            return text
        for placeholder, original in self._forward.items():
            text = text.replace(placeholder, original)
        return text

    @property
    def mapping(self) -> Dict[str, str]:
        return dict(self._forward)

    def __len__(self) -> int:
        return len(self._forward)
