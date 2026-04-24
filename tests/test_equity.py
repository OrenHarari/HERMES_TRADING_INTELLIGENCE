"""§3 Capital tracking tests. 5-trade fixture matches §3.5 table."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from hermes.equity import EquityTracker

NY = ZoneInfo("America/New_York")


def test_equity_starts_at_1000():
    t = EquityTracker(starting_equity=1000.0)
    assert t.equity == 1000.0
    assert t.running_peak == 1000.0
    assert t.max_drawdown_dollars == 0.0
    assert t.max_drawdown_pct == 0.0


def test_equity_five_trade_walkthrough():
    """Spec §3.5 canonical table."""
    pnls = [-1.50, +21.80, -10.05, -9.90, +18.20]
    tracker = EquityTracker(starting_equity=1000.0)
    for p in pnls:
        tracker.apply_pnl(p)
    assert tracker.equity == pytest.approx(1018.55, abs=1e-9)
    assert tracker.running_peak == pytest.approx(1020.30, abs=1e-9)
    # max DD in % from peak: (1020.30 -> 1000.35) = -19.95 -> 19.95 / 1020.30 = 0.01955... ≈ 1.955%
    assert tracker.max_drawdown_pct == pytest.approx(
        (1020.30 - 1000.35) / 1020.30, abs=1e-6
    )
    # Return
    assert tracker.equity - 1000.0 == pytest.approx(18.55, abs=1e-9)


def test_halt_below_100():
    """§3.3: equity < $100 → halt new trades."""
    tracker = EquityTracker(starting_equity=1000.0, halt_below=100.0)
    tracker.apply_pnl(-901.0)  # equity = 99.00 < 100 → halted
    assert tracker.halted is True
    tracker.apply_pnl(+50.0)  # applies but halted stays true (halt is monotonic)
    assert tracker.halted is True


def test_halt_flag_does_not_reverse_on_recovery():
    tracker = EquityTracker(starting_equity=1000.0, halt_below=100.0)
    tracker.apply_pnl(-950.0)
    assert tracker.halted is True
    tracker.apply_pnl(+1000.0)  # equity back up; halt is sticky
    assert tracker.halted is True


def test_r_is_fixed_dollars():
    """§3.1: R = $10 fixed, does NOT scale with equity."""
    tracker = EquityTracker(starting_equity=1000.0, r_dollars=10.0)
    tracker.apply_pnl(+500.0)
    assert tracker.r_dollars == 10.0


def test_drawdown_dollars():
    tracker = EquityTracker(starting_equity=1000.0)
    tracker.apply_pnl(+50.0)  # peak 1050
    tracker.apply_pnl(-30.0)  # 1020, dd = 30
    assert tracker.max_drawdown_dollars == pytest.approx(30.0, abs=1e-9)
    tracker.apply_pnl(-100.0)  # 920, dd = 130
    assert tracker.max_drawdown_dollars == pytest.approx(130.0, abs=1e-9)


def test_equity_curve_records_each_trade():
    tracker = EquityTracker(starting_equity=1000.0)
    ts = datetime(2026, 3, 24, 10, 30, tzinfo=NY)
    tracker.apply_pnl(+10.0, exit_ts=ts, trade_id="A")
    tracker.apply_pnl(-5.0, exit_ts=ts + timedelta(minutes=10), trade_id="B")
    assert len(tracker.curve) == 2
    assert tracker.curve[0]["trade_id"] == "A"
    assert tracker.curve[1]["trade_id"] == "B"
    assert tracker.curve[0]["equity_after"] == pytest.approx(1010.0)
    assert tracker.curve[1]["equity_after"] == pytest.approx(1005.0)
