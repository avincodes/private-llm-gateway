"""Substitution engine — first pass.

Replaces detected entities with <LABEL_N> placeholders. No reverse pass
yet; that's coming in the next commit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .detect import Entity


@dataclass
class SubstitutionEngine:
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
            label = ent.label.upper()
            self._counters[label] = self._counters.get(label, 0) + 1
            out.append(f"<{label}_{self._counters[label]}>")
            cursor = ent.end
        out.append(text[cursor:])
        return "".join(out)
