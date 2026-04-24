"""Adaptive Orchestration Policy (policy, not doctrine) — thin stub for MVP.

This is the ONLY module allowed to import both hermes.sequence and hermes.amd.
The Master controller must call classifiers only through this module.

Behavior in MVP:
- Calls both classifiers, records both reads (even if both are None), and
  emits a `classifier_alignment` tag consistent with §2.1 of the spec.
- Never vetoes an entry. Classifiers tag, they do not gate (spec §C1 / MVP rule).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from hermes import amd as amd_mod
from hermes import sequence as seq_mod


@dataclass(frozen=True)
class OrchestratorRead:
    sequence_state: Optional[str]
    sequence_confidence: Optional[str]
    amd_state: Optional[str]
    amd_confidence: Optional[str]
    alignment: str  # "agree" | "disagree" | "one_silent" | "both_silent"


def _alignment(seq: Optional[object], amd: Optional[object]) -> str:
    if seq is None and amd is None:
        return "both_silent"
    if seq is None or amd is None:
        return "one_silent"
    # MVP: with classifiers returning None, we never reach agree/disagree logic.
    # Future hook-in point: compare directional bias extracted from seq and amd.
    return "agree"


def classify(bars=None, context: Optional[dict] = None) -> OrchestratorRead:
    seq = seq_mod.classify(bars=bars, context=context)
    amd = amd_mod.classify(bars=bars, context=context)
    return OrchestratorRead(
        sequence_state=seq.state if seq else None,
        sequence_confidence=seq.confidence if seq else None,
        amd_state=amd.state if amd else None,
        amd_confidence=amd.confidence if amd else None,
        alignment=_alignment(seq, amd),
    )
