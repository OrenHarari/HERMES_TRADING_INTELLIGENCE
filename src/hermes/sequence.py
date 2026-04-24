"""Sequence classifier wrapper.

MVP: returns None (classifier OFF). When an LLM backend is wired in later,
this module is the only place that will touch the sequence prompt.

Architectural invariant: DO NOT import from hermes.amd or hermes.master here.
The orchestrator is the only caller allowed to co-use both classifiers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SequenceRead:
    state: str
    confidence: str  # "High" | "Medium" | "Low"


def classify(bars=None, context: Optional[dict] = None) -> Optional[SequenceRead]:
    """Return a sequence-state read, or None to signal 'classifier silent'.

    In MVP, the classifier is intentionally OFF so every trade is tagged
    sequence_state_at_entry=None. This establishes the baseline against which
    classifier lift will later be measured (spec §4).
    """
    return None
