"""§6 basic stats."""

from __future__ import annotations

import math
from typing import Iterable


def expectancy_per_r(pnl_rs: Iterable[float]) -> float:
    lst = list(pnl_rs)
    if not lst:
        return 0.0
    return sum(lst) / len(lst)


def compute_mar(return_pct: float, max_drawdown_pct: float) -> float:
    """§6.2 MAR. Returns +inf if drawdown is zero (flagged elsewhere in reports)."""
    if max_drawdown_pct == 0.0:
        return math.inf
    return return_pct / max_drawdown_pct


def max_drawdown_pct(equity_curve: Iterable[float]) -> float:
    curve = list(equity_curve)
    if not curve:
        return 0.0
    peak = curve[0]
    worst = 0.0
    for x in curve:
        if x > peak:
            peak = x
        if peak > 0:
            dd = (peak - x) / peak
            if dd > worst:
                worst = dd
    return worst
