"""§2 Trade dataclass invariants and derivation rules."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from hermes.trade import Trade, TradeValidationError, make_trade_id

NY = ZoneInfo("America/New_York")


def _base_trade_kwargs():
    signal_ts = datetime(2026, 3, 24, 10, 1, tzinfo=NY)
    entry_ts = datetime(2026, 3, 24, 10, 2, tzinfo=NY)
    exit_ts = datetime(2026, 3, 24, 10, 26, tzinfo=NY)
    return dict(
        trade_id=make_trade_id("TSLA", signal_ts, "run-1"),
        run_id="run-1",
        schema_version="1.0.0",
        symbol="TSLA",
        setup="ORB-30-strict",
        side="long",
        signal_ts=signal_ts,
        entry_ts=entry_ts,
        exit_ts=exit_ts,
        entry_price=386.316,
        stop_price=380.10,
        exit_price=385.384,
        exit_reason="weak_close",
        r_dollars=10.0,
        risk_per_share=6.216,
        qty=1.6086,
        notional_at_entry=386.316 * 1.6086,
        pnl_dollars=(385.384 - 386.316) * 1.6086,
        pnl_r=((385.384 - 386.316) * 1.6086) / 10.0,
        holding_bars=24,
        mae_dollars=-2.10,
        mfe_dollars=1.45,
        equity_before=1000.00,
        equity_after=1000.00 + (385.384 - 386.316) * 1.6086,
        sequence_state_at_entry=None,
        sequence_state_at_exit=None,
        sequence_confidence_at_entry=None,
        amd_state_at_entry=None,
        amd_state_at_exit=None,
        amd_confidence_at_entry=None,
        classifier_alignment="both_silent",
        prompt_versions={"master": "v1@abc"},
        entry_reason={
            "setup": "ORB-30-strict",
            "triggers": ["breakout", "volume_ok", "above_vwap"],
            "signal_close": 386.10,
            "or_high": 385.00,
            "vol_ratio": 1.647,
            "vwap_at_signal": 383.80,
        },
        exit_reason_detail={
            "rule": "weak_close",
            "bar_5m_close": 385.95,
            "bar_5m_low": 385.80,
            "bar_5m_range": 1.30,
            "bottom_25pct_cutoff": 386.125,
        },
        mistake_flag=False,
        mistake_reason="",
        mistake_tags=[],
        fast_failure_flag=False,
        notes="",
    )


def test_trade_happy_path_builds():
    t = Trade(**_base_trade_kwargs())
    assert t.symbol == "TSLA"
    assert t.exit_reason == "weak_close"


def test_trade_id_is_deterministic():
    signal_ts = datetime(2026, 3, 24, 10, 1, tzinfo=NY)
    a = make_trade_id("TSLA", signal_ts, "run-1")
    b = make_trade_id("TSLA", signal_ts, "run-1")
    assert a == b
    # Different run_id → different id
    c = make_trade_id("TSLA", signal_ts, "run-2")
    assert a != c
    # ULID-shaped: 26-char Crockford base32, uppercase
    assert len(a) == 26
    assert a.isupper()


def test_invariant_entry_ts_after_signal_ts():
    kw = _base_trade_kwargs()
    kw["entry_ts"] = kw["signal_ts"]  # violation
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_invariant_exit_ts_after_entry_ts():
    kw = _base_trade_kwargs()
    kw["exit_ts"] = kw["entry_ts"]
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_invariant_stop_lt_entry_for_long():
    kw = _base_trade_kwargs()
    kw["stop_price"] = kw["entry_price"] + 0.01
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_invariant_qty_positive_and_no_leverage():
    kw = _base_trade_kwargs()
    kw["qty"] = -1.0
    with pytest.raises(TradeValidationError):
        Trade(**kw)

    kw = _base_trade_kwargs()
    # qty * entry_price > equity_before → leverage violation
    kw["qty"] = 10.0
    kw["notional_at_entry"] = 10.0 * kw["entry_price"]
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_invariant_pnl_r_matches_pnl_dollars():
    kw = _base_trade_kwargs()
    kw["pnl_r"] = 99.9  # wrong
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_invariant_equity_after_matches_pnl():
    kw = _base_trade_kwargs()
    kw["equity_after"] = 99999.0
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_invariant_exit_reason_enum():
    kw = _base_trade_kwargs()
    kw["exit_reason"] = "bogus"
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_invariant_mae_nonpositive_mfe_nonnegative():
    kw = _base_trade_kwargs()
    kw["mae_dollars"] = 0.5  # MAE should be <= 0
    with pytest.raises(TradeValidationError):
        Trade(**kw)

    kw = _base_trade_kwargs()
    kw["mfe_dollars"] = -0.5  # MFE should be >= 0
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_mistake_flag_derivation_clean():
    kw = _base_trade_kwargs()
    kw["mistake_tags"] = []
    kw["mistake_flag"] = False
    kw["mistake_reason"] = ""
    Trade(**kw)  # no raise


def test_mistake_flag_derivation_with_tags():
    kw = _base_trade_kwargs()
    kw["mistake_tags"] = ["M06_no_exit_rule_applied"]
    kw["mistake_flag"] = True
    kw["mistake_reason"] = "M06_no_exit_rule_applied"
    Trade(**kw)  # no raise


def test_mistake_flag_derivation_mismatch_raises():
    kw = _base_trade_kwargs()
    kw["mistake_tags"] = ["M06_no_exit_rule_applied"]
    kw["mistake_flag"] = False  # inconsistent
    with pytest.raises(TradeValidationError):
        Trade(**kw)


def test_mistake_reason_deterministic_sorted_joined():
    kw = _base_trade_kwargs()
    kw["mistake_tags"] = ["M08_revenge", "M06_no_exit_rule_applied"]
    kw["mistake_flag"] = True
    kw["mistake_reason"] = "M06_no_exit_rule_applied;M08_revenge"  # sorted
    Trade(**kw)

    # Unsorted reason should fail
    kw2 = _base_trade_kwargs()
    kw2["mistake_tags"] = ["M08_revenge", "M06_no_exit_rule_applied"]
    kw2["mistake_flag"] = True
    kw2["mistake_reason"] = "M08_revenge;M06_no_exit_rule_applied"
    with pytest.raises(TradeValidationError):
        Trade(**kw2)


def test_fast_failure_flag_independent_of_mistake_flag():
    # Trade can be fast-failure without being a mistake (C3 resolution).
    kw = _base_trade_kwargs()
    kw["fast_failure_flag"] = True
    kw["mistake_flag"] = False
    kw["mistake_tags"] = []
    kw["mistake_reason"] = ""
    Trade(**kw)  # no raise


def test_all_required_fields_present():
    """§7.5.5: every closed trade has all required logging fields non-missing
    (nullable fields explicitly None, not absent)."""
    t = Trade(**_base_trade_kwargs())
    required = [
        "trade_id",
        "setup",
        "sequence_state_at_entry",
        "amd_state_at_entry",
        "entry_reason",
        "exit_reason",
        "exit_reason_detail",
        "mistake_flag",
        "mistake_reason",
        "fast_failure_flag",
        "pnl_dollars",
        "pnl_r",
    ]
    for field_name in required:
        assert hasattr(t, field_name), f"missing field {field_name}"
