"""§5 Mistake aggregator + clean-win patterns."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


def _coerce_aware(dt) -> datetime:
    if isinstance(dt, datetime):
        if dt.tzinfo is None:
            return dt.replace(tzinfo=NY)
        return dt
    # pandas Timestamp and similar
    return dt.to_pydatetime() if hasattr(dt, "to_pydatetime") else dt


def aggregate_mistakes(
    trades: Iterable[dict],
    window_days: int = 30,
    now: Optional[datetime] = None,
) -> list[dict]:
    """Return one row per mistake code within window: {code, count, rate, pnl_impact}.

    A trade contributes to a code C if C ∈ trade['mistake_tags'].
    Rate is over the total trade count in the window (not only mistakes).
    """
    if now is None:
        now = datetime.now(tz=NY)
    now = _coerce_aware(now)
    cutoff = now - timedelta(days=window_days)

    windowed = []
    for t in trades:
        ts = _coerce_aware(t["exit_ts"])
        if ts >= cutoff:
            windowed.append(t)

    total = len(windowed)
    by_code: dict[str, dict] = {}
    for t in windowed:
        for code in t.get("mistake_tags") or []:
            row = by_code.setdefault(code, {"code": code, "count": 0, "pnl_impact": 0.0})
            row["count"] += 1
            row["pnl_impact"] += float(t.get("pnl_dollars", 0.0))
    for row in by_code.values():
        row["rate"] = (row["count"] / total) if total else 0.0
    return list(by_code.values())


def find_recurring_patterns(aggregated: Iterable[dict], min_count: int = 3) -> list[dict]:
    """§5.1: recurring pattern = count >= min_count AND pnl_impact < 0."""
    return [r for r in aggregated if r["count"] >= min_count and r["pnl_impact"] < 0]


def aggregate_clean_wins(trades: Iterable[dict]) -> list[dict]:
    """§5.2: clean-process win = pnl>0 AND no mistake_tags AND exit_reason != 'eod'."""
    out = []
    for t in trades:
        if float(t.get("pnl_dollars", 0.0)) <= 0:
            continue
        if t.get("mistake_tags"):
            continue
        if t.get("exit_reason") == "eod":
            continue
        out.append(t)
    return out
