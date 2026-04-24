"""§1 ORB-30-strict setup."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Optional

import pandas as pd

NAME = "ORB-30-strict"

ENTRY_FRICTION = 1.0003
EXIT_FRICTION = 0.9997
GAP_SKIP_THRESHOLD = 0.005
VOLUME_MULTIPLE = 1.5
MINUTES_PER_SESSION = 390

OR_START = time(9, 30)
OR_END_EXCLUSIVE = time(10, 0)
ENTRY_CUTOFF = time(15, 30)
EOD_FORCE_FLAT = time(15, 55)


@dataclass
class ORSnapshot:
    or_high: float
    or_low: float
    frozen_at: pd.Timestamp


@dataclass
class EntrySignal:
    signal_ts: pd.Timestamp
    signal_close: float
    or_high: float
    or_low: float
    vol_ratio: float
    vwap_at_signal: float


@dataclass
class Skip:
    ts: pd.Timestamp
    reason: str


class ORB30Strict:
    name = NAME

    def compute_opening_range(self, bars: pd.DataFrame) -> ORSnapshot:
        times = bars.index.time
        mask = (times >= OR_START) & (
            [t < OR_END_EXCLUSIVE for t in times]
        )
        or_bars = bars.loc[mask]
        if or_bars.empty:
            raise ValueError("No OR bars between 09:30 and 10:00")
        frozen_at = or_bars.index[-1] + pd.Timedelta(minutes=1)
        return ORSnapshot(
            or_high=float(or_bars["high"].max()),
            or_low=float(or_bars["low"].min()),
            frozen_at=frozen_at,
        )

    @staticmethod
    def avg_vol_per_min(volume_history: pd.DataFrame) -> float:
        """§1.3: mean(total_daily_volume / 390) across prior 20 days."""
        return float((volume_history["total_volume"] / MINUTES_PER_SESSION).mean())

    @staticmethod
    def compute_vwap(bars: pd.DataFrame) -> pd.Series:
        typical = (bars["high"] + bars["low"] + bars["close"]) / 3.0
        cum_vp = (typical * bars["volume"]).cumsum()
        cum_v = bars["volume"].cumsum().replace(0, pd.NA)
        return (cum_vp / cum_v).astype(float)

    def find_entry(
        self,
        bars: pd.DataFrame,
        or_snap: ORSnapshot,
        vwap: pd.Series,
        avg_vol: float,
        after_ts: Optional[pd.Timestamp] = None,
    ) -> Optional[EntrySignal]:
        """Return the first bar at/after 10:00 (and after after_ts) satisfying all preconditions."""
        vol_gate = avg_vol * VOLUME_MULTIPLE
        for ts, row in bars.iterrows():
            t = ts.time()
            if t < OR_END_EXCLUSIVE:
                continue
            if t >= ENTRY_CUTOFF:
                break
            if after_ts is not None and ts <= after_ts:
                continue
            close = float(row["close"])
            if close <= or_snap.or_high:
                continue
            if float(row["volume"]) < vol_gate:
                continue
            vw = float(vwap.loc[ts])
            if close <= vw:
                continue
            return EntrySignal(
                signal_ts=ts,
                signal_close=close,
                or_high=or_snap.or_high,
                or_low=or_snap.or_low,
                vol_ratio=float(row["volume"]) / avg_vol,
                vwap_at_signal=vw,
            )
        return None
