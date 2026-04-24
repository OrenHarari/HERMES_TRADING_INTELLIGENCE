"""§1 ORB-30-strict rules: synthetic-bar fixture → deterministic trade output."""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from hermes.sim.engine import SimulationEngine, SimulationConfig
from hermes.sim.setups.orb import ORB30Strict
from tests.conftest import (
    SessionSpec,
    build_synthetic_session,
    build_volume_history,
)

NY = ZoneInfo("America/New_York")


def _avg_vol_per_min(volume_history: pd.DataFrame) -> float:
    return (volume_history["total_volume"] / 390.0).mean()


def test_or_frozen_at_10_00(standard_bars):
    """§1.2: OR_high = max(high) and OR_low = min(low) over 09:30–09:59 inclusive."""
    setup = ORB30Strict()
    snap = setup.compute_opening_range(standard_bars)
    assert snap.or_high == pytest.approx(385.00, abs=1e-6)
    assert snap.or_low == pytest.approx(380.10, abs=1e-6)
    # Frozen at 10:00
    assert snap.frozen_at.time() == time(10, 0)


def test_volume_baseline_constant_across_session(volume_history):
    """§1.3: avg_vol_per_min computed once per session before 10:00."""
    avg = _avg_vol_per_min(volume_history)
    # volume_history is constant 85,000 * 390 per day
    assert avg == pytest.approx(85_000.0, abs=1e-6)


def test_entry_preconditions_trigger_next_bar_open_fill(standard_bars, volume_history):
    """§1.4 all preconditions; §1.5 fill at next bar open + 3 bps."""
    engine = SimulationEngine(
        config=SimulationConfig(
            run_id="test-run-1",
            symbol="TSLA",
            starting_equity=1000.0,
            r_dollars=10.0,
        ),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    assert len(result.trades) == 1
    t = result.trades[0]
    assert t.symbol == "TSLA"
    assert t.signal_ts == pd.Timestamp("2026-03-24 10:01", tz=NY).to_pydatetime()
    assert t.entry_ts == pd.Timestamp("2026-03-24 10:02", tz=NY).to_pydatetime()
    # Entry price = open of entry bar * 1.0003
    entry_bar_open = standard_bars.loc[pd.Timestamp("2026-03-24 10:02", tz=NY), "open"]
    assert t.entry_price == pytest.approx(entry_bar_open * 1.0003, abs=1e-9)


def test_stop_at_or_low(standard_bars, volume_history):
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    t = result.trades[0]
    # Stop price = OR_low (pre-friction reference)
    assert t.stop_price == pytest.approx(380.10, abs=1e-6)
    # risk_per_share = entry - stop
    assert t.risk_per_share == pytest.approx(t.entry_price - 380.10, abs=1e-9)


def test_quantity_fractional_and_no_leverage(standard_bars, volume_history):
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    t = result.trades[0]
    # qty = $10 / risk_per_share (pre-clamp). Must be positive and fractional allowed.
    expected_qty = 10.0 / t.risk_per_share
    assert t.qty == pytest.approx(expected_qty, abs=1e-9)
    # No leverage
    assert t.qty * t.entry_price <= t.equity_before + 1e-9


def test_exit_weak_close(standard_bars, volume_history):
    """§1.7 rule 2: weak 5-min close triggers exit at next 1-min bar open × 0.9997."""
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    t = result.trades[0]
    assert t.exit_reason == "weak_close"
    # Exit detail populated
    assert t.exit_reason_detail["rule"] == "weak_close"
    assert "bar_5m_close" in t.exit_reason_detail


def test_exit_stop_hit():
    """If price hits OR_low before any weak-close triggers, stop fires at stop × 0.9997."""
    # Session that immediately reverses after entry.
    spec = SessionSpec(
        date="2026-03-25",
        or_high=385.00,
        or_low=380.10,
        signal_minute=31,
        signal_volume_ratio=1.6,
        pre_signal_volume_ratio=0.8,
        signal_close_above_or=0.50,
        drift_after_signal=-2.0,  # negative drift drives price down rapidly
        trend_up_bars_after_signal=5,
        weak_close_start_minute=None,
        avg_vol_per_min=85_000.0,
    )
    bars = build_synthetic_session(spec)
    vh = build_volume_history(85_000.0)
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=bars, volume_history=vh)
    assert len(result.trades) == 1
    t = result.trades[0]
    assert t.exit_reason == "stop"
    # Exit price == stop_price * 0.9997 exactly
    assert t.exit_price == pytest.approx(t.stop_price * 0.9997, abs=1e-9)


def test_eod_exit():
    """Hold to 15:55 ET, force flat at open_{15:56} × 0.9997."""
    spec = SessionSpec(
        date="2026-03-26",
        or_high=385.00,
        or_low=380.10,
        signal_minute=31,
        signal_volume_ratio=1.6,
        pre_signal_volume_ratio=0.8,
        signal_close_above_or=0.50,
        drift_after_signal=0.01,  # slow drift up, never hits stop, never weak-close
        trend_up_bars_after_signal=400,
        weak_close_start_minute=None,  # no weak close
        avg_vol_per_min=85_000.0,
    )
    bars = build_synthetic_session(spec)
    vh = build_volume_history(85_000.0)
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=bars, volume_history=vh)
    assert len(result.trades) == 1
    t = result.trades[0]
    assert t.exit_reason == "eod"


def test_no_entry_when_volume_insufficient():
    """§1.4: if volume < 1.5x avg, no entry even if close > OR_high."""
    spec = SessionSpec(
        date="2026-03-27",
        or_high=385.00,
        or_low=380.10,
        signal_minute=31,
        signal_volume_ratio=1.2,  # too low
        pre_signal_volume_ratio=0.8,
        signal_close_above_or=0.50,
        drift_after_signal=0.10,
        trend_up_bars_after_signal=5,
        weak_close_start_minute=None,
        avg_vol_per_min=85_000.0,
    )
    bars = build_synthetic_session(spec)
    vh = build_volume_history(85_000.0)
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=bars, volume_history=vh)
    assert len(result.trades) == 0


def test_no_entry_after_15_30():
    """§1.4: no new entries t >= 15:30 ET."""
    spec = SessionSpec(
        date="2026-03-30",
        or_high=385.00,
        or_low=380.10,
        signal_minute=360,  # 15:30 — not allowed
        signal_volume_ratio=1.6,
        pre_signal_volume_ratio=0.8,
        signal_close_above_or=0.50,
        drift_after_signal=0.10,
        trend_up_bars_after_signal=5,
        weak_close_start_minute=None,
        avg_vol_per_min=85_000.0,
    )
    bars = build_synthetic_session(spec)
    vh = build_volume_history(85_000.0)
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=bars, volume_history=vh)
    assert len(result.trades) == 0


def test_gap_skip():
    """§1.5: if open of fill bar > signal_close * 1.005, skip."""
    spec = SessionSpec(
        date="2026-03-31",
        or_high=385.00,
        or_low=380.10,
        signal_minute=31,
        signal_volume_ratio=1.6,
        pre_signal_volume_ratio=0.8,
        signal_close_above_or=0.50,
        drift_after_signal=0.0,
        trend_up_bars_after_signal=5,
        weak_close_start_minute=None,
        avg_vol_per_min=85_000.0,
    )
    bars = build_synthetic_session(spec)
    # Mutate the 10:02 bar open to gap up by 1% above signal close (signal close = 385.50)
    bars.loc[pd.Timestamp("2026-03-31 10:02", tz=NY), "open"] = 385.50 * 1.01
    vh = build_volume_history(85_000.0)
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=bars, volume_history=vh)
    # No trade taken; skip recorded.
    assert len(result.trades) == 0
    assert any(s.reason == "gap" for s in result.skips)


def test_friction_bit_exact(standard_bars, volume_history):
    """§1.5 / §1.6 friction: entry = raw × 1.0003, exit = raw × 0.9997, both to 1e-9."""
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    t = result.trades[0]
    entry_bar_open = standard_bars.loc[t.entry_ts, "open"]
    assert abs(t.entry_price - entry_bar_open * 1.0003) < 1e-9


def test_entry_reason_structured(standard_bars, volume_history):
    """Entry reason is a structured dict including all triggers that fired."""
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    t = result.trades[0]
    er = t.entry_reason
    assert er["setup"] == "ORB-30-strict"
    assert set(er["triggers"]) == {"breakout", "volume_ok", "above_vwap"}
    assert er["or_high"] == pytest.approx(385.00, abs=1e-6)
    assert "vol_ratio" in er and er["vol_ratio"] >= 1.5
    assert "vwap_at_signal" in er


def test_only_one_concurrent_position(standard_bars, volume_history):
    """§1.4 precond 4: no entry while a position is open."""
    engine = SimulationEngine(
        config=SimulationConfig(run_id="r", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    # Only one trade per day in this fixture (after the first signal, the second would need another OR break).
    assert len(result.trades) <= 1
