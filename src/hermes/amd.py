"""Deterministic AMD classifier (MVP, no LLM dependency)."""

from __future__ import annotations

from typing import Optional, Sequence


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _to_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _bar_get(bar: object, key: str, default: float = 0.0) -> float:
    if isinstance(bar, dict):
        return _to_float(bar.get(key), default=default)
    return _to_float(getattr(bar, key, default), default=default)


def _label_from_value(value: float) -> str:
    if value >= 0.66:
        return "accumulation"
    if value <= 0.34:
        return "distribution"
    return "neutral"


def classify(bars=None, context: Optional[dict] = None) -> dict:
    """Return a normalized AMD signal in [0, 1] and derived label."""
    _ = context  # context kept for signature stability

    if not isinstance(bars, Sequence) or len(bars) < 3:
        amd_value = 0.5
        return {"amd_value": amd_value, "amd_label": _label_from_value(amd_value)}

    window = list(bars[-20:])
    closes = [_bar_get(b, "close") for b in window]
    highs = [_bar_get(b, "high") for b in window]
    lows = [_bar_get(b, "low") for b in window]

    n = len(window)
    close_last = closes[-1]
    close_first = closes[0]
    hh = max(highs) if highs else close_last
    ll = min(lows) if lows else close_last
    span = max(hh - ll, 1e-9)

    # 1) Accumulation/distribution proxy: directional progression over window.
    trend_score = _clamp01(0.5 + 0.5 * ((close_last - close_first) / span))

    # 2) Price vs range: where last close sits in local range.
    position_score = _clamp01((close_last - ll) / span)

    # 3) Volatility regime: contraction supports accumulation, expansion supports distribution.
    ranges = [max(h - l, 0.0) for h, l in zip(highs, lows)]
    split = max(1, n // 2)
    older_avg = (sum(ranges[:split]) / len(ranges[:split])) if ranges[:split] else 0.0
    newer_avg = (sum(ranges[split:]) / len(ranges[split:])) if ranges[split:] else older_avg
    vol_ratio = newer_avg / (older_avg + 1e-6)
    vol_ratio = min(vol_ratio, 3.0)
    contraction_score = _clamp01((1.5 - vol_ratio) / 1.5)

    amd_value = _clamp01(
        0.25 * trend_score +
        0.25 * position_score +
        0.50 * contraction_score
    )
    return {"amd_value": amd_value, "amd_label": _label_from_value(amd_value)}
