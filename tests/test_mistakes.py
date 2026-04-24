"""§5 mistake aggregator and success patterns."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from hermes.evaluation.aggregators import (
    aggregate_mistakes,
    find_recurring_patterns,
    aggregate_clean_wins,
)

NY = ZoneInfo("America/New_York")


FIXED_NOW = datetime(2026, 3, 24, 15, 0, tzinfo=NY)


def _mk(tid, tags, pnl, exit_ts=None, **kw):
    if exit_ts is None:
        exit_ts = FIXED_NOW
    base = dict(
        trade_id=tid,
        mistake_tags=tags,
        mistake_flag=len(tags) > 0,
        pnl_dollars=pnl,
        exit_ts=exit_ts,
        sequence_state_at_entry=None,
        amd_state_at_entry=None,
        exit_reason="weak_close",
        fast_failure_flag=False,
    )
    base.update(kw)
    return base


def test_aggregate_mistakes_counts_and_pnl():
    trades = [
        _mk("t1", ["M06_no_exit_rule_applied"], -5.0),
        _mk("t2", ["M06_no_exit_rule_applied"], -10.0),
        _mk("t3", ["M08_revenge"], -3.0),
        _mk("t4", [], +10.0),  # clean, excluded
    ]
    result = aggregate_mistakes(trades, window_days=30, now=FIXED_NOW)
    by_code = {r["code"]: r for r in result}
    assert by_code["M06_no_exit_rule_applied"]["count"] == 2
    assert by_code["M06_no_exit_rule_applied"]["pnl_impact"] == pytest.approx(-15.0)
    assert by_code["M08_revenge"]["count"] == 1


def test_recurring_pattern_requires_count_ge_3_and_negative_pnl():
    """§5.1: recurring pattern = count >= 3 AND pnl_impact < 0."""
    agg = [
        {"code": "M06", "count": 4, "pnl_impact": -28.10},  # recurring
        {"code": "M08", "count": 3, "pnl_impact": -19.40},  # recurring
        {"code": "M99", "count": 3, "pnl_impact": +5.0},    # not recurring (positive)
        {"code": "M77", "count": 2, "pnl_impact": -5.0},    # not recurring (count<3)
    ]
    recurring = find_recurring_patterns(agg)
    codes = {r["code"] for r in recurring}
    assert codes == {"M06", "M08"}


def test_rolling_window_filters_old_trades():
    now = datetime(2026, 3, 24, 15, 0, tzinfo=NY)
    old = _mk("old", ["M06_no_exit_rule_applied"], -50.0, exit_ts=now - timedelta(days=60))
    recent = _mk("recent", ["M06_no_exit_rule_applied"], -5.0, exit_ts=now)
    result = aggregate_mistakes([old, recent], window_days=30, now=now)
    by_code = {r["code"]: r for r in result}
    # Only 'recent' in window
    assert by_code["M06_no_exit_rule_applied"]["count"] == 1


def test_clean_wins_excludes_mistakes_and_eod_exits():
    """§5.2: clean-process win = pnl > 0 AND no mistake_tags AND exit_reason != 'eod'."""
    trades = [
        _mk("w1", [], +5.0, sequence_state_at_entry="BullishSequence", exit_reason="weak_close"),
        _mk("w2", [], +3.0, sequence_state_at_entry="BullishSequence", exit_reason="eod"),  # eod → excluded
        _mk("w3", ["M08_revenge"], +4.0, exit_reason="weak_close"),  # mistake → excluded
        _mk("w4", [], -1.0, exit_reason="weak_close"),  # loss → excluded
    ]
    wins = aggregate_clean_wins(trades)
    assert len(wins) == 1
    assert wins[0]["trade_id"] == "w1"
