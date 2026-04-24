"""Shared test fixtures.

Synthetic bar generation for deterministic ORB-30-strict unit tests.
No real market data required; fixtures are computed in-process.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


@dataclass
class SessionSpec:
    """Describes a synthetic trading session."""

    date: str  # "YYYY-MM-DD"
    or_high: float
    or_low: float
    signal_minute: int  # minute-of-session for the signal bar (0 = 09:30, so 31 = 10:01)
    signal_volume_ratio: float  # volume_t / avg_vol_per_min on the signal bar
    pre_signal_volume_ratio: float = 0.8  # volume on the bar just before signal (used for "volume insufficient" cases)
    signal_close_above_or: float = 1.10  # $ above or_high at signal close
    drift_after_signal: float = 0.2  # per-minute drift in $
    trend_up_bars_after_signal: int = 5
    weak_close_start_minute: int | None = None  # minute at which to inject a weak 5m close (relative to session start)
    eod_price: float | None = None  # override close at 15:55 if set
    avg_vol_per_min: float = 85_000.0  # baseline average (used to size volumes)
    base_price: float | None = None  # default: or_low


def _session_minutes(date: str) -> pd.DatetimeIndex:
    start = pd.Timestamp(f"{date} 09:30:00", tz=NY)
    end = pd.Timestamp(f"{date} 15:59:00", tz=NY)
    return pd.date_range(start, end, freq="1min", tz=NY)


def build_synthetic_session(spec: SessionSpec) -> pd.DataFrame:
    """Build a 390-bar synthetic session matching the given spec.

    Returns a DataFrame indexed by tz-aware NY timestamps with columns:
      open, high, low, close, volume
    """
    idx = _session_minutes(spec.date)
    n = len(idx)
    base = spec.base_price if spec.base_price is not None else spec.or_low
    open_ = np.zeros(n)
    high = np.zeros(n)
    low = np.zeros(n)
    close = np.zeros(n)
    volume = np.full(n, spec.avg_vol_per_min * 0.8)

    # --- OR phase: 30 bars, 09:30..09:59 ---
    # Simple shape: anchor high at or_high on bar 2 and low at or_low on bar 10.
    or_bars = 30
    for i in range(or_bars):
        c = base + (spec.or_high - base) * (0.5 + 0.05 * np.sin(i))
        open_[i] = c - 0.05
        close[i] = c
        high[i] = c + 0.15
        low[i] = c - 0.15
    # Pin OR extremes
    high[2] = spec.or_high
    low[10] = spec.or_low
    # Ensure no bar in OR exceeds these extremes
    for i in range(or_bars):
        if high[i] > spec.or_high:
            high[i] = spec.or_high
        if low[i] < spec.or_low:
            low[i] = spec.or_low
        # Keep close within [low, high]
        close[i] = min(max(close[i], low[i]), high[i])
        open_[i] = min(max(open_[i], low[i]), high[i])

    # --- Post-OR phase ---
    # Bars 30+ are 10:00 onward. Hold below or at OR_high until signal bar.
    signal_idx = spec.signal_minute
    if signal_idx <= or_bars:
        raise ValueError("signal_minute must be > 30 (post-OR)")

    # Pre-signal bars: oscillate just below or_high, insufficient volume.
    for i in range(or_bars, signal_idx):
        c = spec.or_high - 0.20
        open_[i] = c - 0.05
        close[i] = c
        high[i] = spec.or_high - 0.05  # does NOT break OR
        low[i] = spec.or_high - 0.35
        volume[i] = spec.avg_vol_per_min * spec.pre_signal_volume_ratio

    # Signal bar: breakout above OR high, sufficient volume.
    signal_close_price = spec.or_high + spec.signal_close_above_or
    open_[signal_idx] = spec.or_high + 0.05
    close[signal_idx] = signal_close_price
    high[signal_idx] = signal_close_price + 0.30
    low[signal_idx] = spec.or_high - 0.05
    volume[signal_idx] = spec.avg_vol_per_min * spec.signal_volume_ratio

    # Post-signal bars: controllable trend + optional weak 5-min close.
    cur = signal_close_price
    for i in range(signal_idx + 1, n):
        if (
            spec.trend_up_bars_after_signal > 0
            and i - signal_idx <= spec.trend_up_bars_after_signal
        ):
            cur += spec.drift_after_signal
            open_[i] = cur - 0.08
            close[i] = cur
            high[i] = cur + 0.20
            low[i] = cur - 0.20
        else:
            # Mild pullback
            cur -= spec.drift_after_signal * 0.4
            open_[i] = cur + 0.04
            close[i] = cur
            high[i] = cur + 0.12
            low[i] = cur - 0.15
        volume[i] = spec.avg_vol_per_min * 1.2

    # Optional: inject a weak 5m close at the specified minute (bar closing in bottom 25%).
    if spec.weak_close_start_minute is not None:
        w = spec.weak_close_start_minute
        # The weak 5m bar is composed of 1-min bars [w, w+4]; we arrange the last bar so its 5m aggregate
        # closes in the bottom 25%. We ensure every 1-min bar within the window stays consistent.
        # Set 5m high high, 5m low low, 5m close near the low.
        hi = cur + 1.00
        lo = cur - 0.40
        high[w] = hi
        low[w] = cur - 0.05
        open_[w] = cur
        close[w] = cur + 0.30
        volume[w] = spec.avg_vol_per_min * 1.2
        for j in range(w + 1, w + 4):
            if j >= n:
                break
            open_[j] = close[j - 1]
            high[j] = min(hi, close[j - 1] + 0.10)
            low[j] = max(lo, close[j - 1] - 0.40)
            close[j] = close[j - 1] - 0.25
            volume[j] = spec.avg_vol_per_min * 1.2
        if w + 4 < n:
            # Final 1-min bar in the 5m window: close near 5m low so 5m close is in bottom 25% of 5m range.
            j = w + 4
            open_[j] = close[j - 1]
            high[j] = close[j - 1] + 0.05
            low[j] = lo
            # pick close slightly above 5m low so it lands in bottom 25%
            close[j] = lo + (hi - lo) * 0.10  # 10% of range → clearly in bottom 25%
            volume[j] = spec.avg_vol_per_min * 1.2

    if spec.eod_price is not None and n > 0:
        last = n - 1
        close[last] = spec.eod_price
        open_[last] = spec.eod_price - 0.05
        high[last] = spec.eod_price + 0.10
        low[last] = spec.eod_price - 0.15

    df = pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )
    df.index.name = "ts"
    return df


def build_volume_history(base_avg_per_min: float, days: int = 20) -> pd.DataFrame:
    """Build a flat prior-20-day volume table: constant total volume per day."""
    total_per_day = base_avg_per_min * 390  # 390 minutes in a regular session
    rows = []
    for d in range(days):
        rows.append({"day_index": d, "total_volume": total_per_day})
    return pd.DataFrame(rows)


@pytest.fixture
def ny_tz():
    return NY


@pytest.fixture
def standard_session_spec():
    """A clean ORB-30-strict long setup that reaches a weak_close exit.

    Mirrors §1.9 example pattern (not literal TSLA values):
    - OR = [380.10, 385.00]
    - signal at minute 31 (= 10:01 ET) with vol_ratio 1.647 (≥ 1.5)
    - trend up 5 bars, then inject weak-close window at minute 55 (10:25)
    """
    return SessionSpec(
        date="2026-03-24",
        or_high=385.00,
        or_low=380.10,
        signal_minute=31,  # 10:01
        signal_volume_ratio=1.647,
        pre_signal_volume_ratio=0.8,
        signal_close_above_or=1.10,  # signal close = 386.10
        drift_after_signal=0.25,
        trend_up_bars_after_signal=5,
        weak_close_start_minute=55,  # 10:25 5m bar starts
        avg_vol_per_min=85_000.0,
    )


@pytest.fixture
def standard_bars(standard_session_spec):
    return build_synthetic_session(standard_session_spec)


@pytest.fixture
def volume_history():
    return build_volume_history(85_000.0, days=20)
