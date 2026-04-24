"""Deterministic signal orchestrator for sequence + AMD (MVP)."""

from __future__ import annotations

from typing import Optional

from hermes import amd as amd_mod
from hermes import sequence as seq_mod


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _to_float(value: object, default: float = 0.5) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_sequence_value(seq_read: object) -> float:
    if seq_read is None:
        return 0.5
    if isinstance(seq_read, dict):
        return _clamp01(_to_float(seq_read.get("sequence_value"), default=0.5))
    return _clamp01(_to_float(getattr(seq_read, "sequence_value", 0.5), default=0.5))


def _extract_amd_value(amd_read: object) -> float:
    if amd_read is None:
        return 0.5
    if isinstance(amd_read, dict):
        return _clamp01(_to_float(amd_read.get("amd_value"), default=0.5))
    return _clamp01(_to_float(getattr(amd_read, "amd_value", 0.5), default=0.5))


def classify(bars=None, context: Optional[dict] = None) -> dict:
    seq = seq_mod.classify(bars=bars, context=context)
    amd = amd_mod.classify(bars=bars, context=context)
    sequence_value = _extract_sequence_value(seq)
    amd_value = _extract_amd_value(amd)
    agreement = _clamp01(1.0 - abs(sequence_value - amd_value))
    combined_value = _clamp01(
        ((0.5 * sequence_value) + (0.5 * amd_value)) *
        (0.5 + (0.5 * agreement))
    )
    return {
        "sequence_value": sequence_value,
        "amd_value": amd_value,
        "combined_value": combined_value,
        "agreement": agreement,
    }
