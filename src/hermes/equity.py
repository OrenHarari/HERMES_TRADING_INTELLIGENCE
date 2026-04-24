"""§3 Capital tracking from $1000.

Fixed R = $10 per trade (does not scale with equity).
No-leverage clamp enforced at sizing time (see sim.engine).
Halt rule: if equity < $100, halt is set (monotonic; does not reverse on recovery).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class EquityTracker:
    starting_equity: float = 1000.0
    r_dollars: float = 10.0
    halt_below: float = 100.0

    equity: float = field(init=False)
    running_peak: float = field(init=False)
    max_drawdown_dollars: float = field(init=False)
    max_drawdown_pct: float = field(init=False)
    halted: bool = field(init=False, default=False)
    curve: list = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        self.equity = self.starting_equity
        self.running_peak = self.starting_equity
        self.max_drawdown_dollars = 0.0
        self.max_drawdown_pct = 0.0

    def apply_pnl(
        self,
        pnl_dollars: float,
        exit_ts: Optional[datetime] = None,
        trade_id: Optional[str] = None,
    ) -> None:
        self.equity += pnl_dollars
        if self.equity > self.running_peak:
            self.running_peak = self.equity
        dd_dollars = self.running_peak - self.equity
        if dd_dollars > self.max_drawdown_dollars:
            self.max_drawdown_dollars = dd_dollars
        if self.running_peak > 0:
            dd_pct = dd_dollars / self.running_peak
            if dd_pct > self.max_drawdown_pct:
                self.max_drawdown_pct = dd_pct
        # Halt is monotonic: once set, stays set.
        if self.equity < self.halt_below:
            self.halted = True
        self.curve.append(
            {
                "trade_id": trade_id,
                "exit_ts": exit_ts,
                "equity_after": self.equity,
                "running_peak": self.running_peak,
                "drawdown_pct": dd_pct if self.running_peak > 0 else 0.0,
            }
        )
