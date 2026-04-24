"""§1 + §3 Simulation engine.

Deterministic, bar-by-bar, long-only, one-position-at-a-time simulator for ORB-30-strict.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time
from typing import Optional

import pandas as pd

from hermes.equity import EquityTracker
from hermes.sim.setups.orb import (
    ORB30Strict,
    EntrySignal,
    ORSnapshot,
    Skip,
    ENTRY_FRICTION,
    EXIT_FRICTION,
    GAP_SKIP_THRESHOLD,
    EOD_FORCE_FLAT,
)
from hermes.trade import SCHEMA_VERSION, Trade, make_trade_id


@dataclass
class SimulationConfig:
    run_id: str
    symbol: str
    starting_equity: float = 1000.0
    r_dollars: float = 10.0
    halt_below: float = 100.0
    prompt_versions: dict = field(default_factory=dict)


@dataclass
class SimResult:
    trades: list
    skips: list
    equity_tracker: EquityTracker


class SimulationEngine:
    def __init__(self, config: SimulationConfig, setup: ORB30Strict) -> None:
        self.config = config
        self.setup = setup

    def run(self, bars: pd.DataFrame, volume_history: pd.DataFrame) -> SimResult:
        cfg = self.config
        equity = EquityTracker(
            starting_equity=cfg.starting_equity,
            r_dollars=cfg.r_dollars,
            halt_below=cfg.halt_below,
        )

        trades: list = []
        skips: list = []

        or_snap = self.setup.compute_opening_range(bars)
        avg_vol = self.setup.avg_vol_per_min(volume_history)
        vwap = self.setup.compute_vwap(bars)

        last_exit_ts: Optional[pd.Timestamp] = None

        # Loop: find signal → build trade → advance past its exit → look for next signal.
        while True:
            if equity.halted:
                break
            sig = self.setup.find_entry(
                bars=bars,
                or_snap=or_snap,
                vwap=vwap,
                avg_vol=avg_vol,
                after_ts=last_exit_ts,
            )
            if sig is None:
                break
            trade_or_skip = self._execute_trade(
                bars=bars, signal=sig, or_snap=or_snap, equity=equity
            )
            if isinstance(trade_or_skip, Skip):
                skips.append(trade_or_skip)
                last_exit_ts = trade_or_skip.ts
                continue
            t = trade_or_skip
            trades.append(t)
            last_exit_ts = pd.Timestamp(t.exit_ts)

        return SimResult(trades=trades, skips=skips, equity_tracker=equity)

    # ------------------------------------------------------------------
    def _execute_trade(
        self,
        bars: pd.DataFrame,
        signal: EntrySignal,
        or_snap: ORSnapshot,
        equity: EquityTracker,
    ):
        # Fill bar = signal_bar + 1
        signal_ts = signal.signal_ts
        fill_ts = signal_ts + pd.Timedelta(minutes=1)
        if fill_ts not in bars.index:
            return Skip(ts=signal_ts, reason="no_fill_bar")

        fill_open_raw = float(bars.loc[fill_ts, "open"])
        # §1.5 gap-skip
        if fill_open_raw > signal.signal_close * (1.0 + GAP_SKIP_THRESHOLD):
            return Skip(ts=signal_ts, reason="gap")

        entry_price = fill_open_raw * ENTRY_FRICTION
        stop_price = or_snap.or_low  # §1.6 pre-friction reference
        risk_per_share = entry_price - stop_price
        if risk_per_share <= 0:
            return Skip(ts=signal_ts, reason="bad_risk")

        qty = self.config.r_dollars / risk_per_share
        # §3.3 no-leverage clamp
        max_qty = equity.equity / entry_price
        if qty * entry_price > equity.equity:
            qty = max_qty
        notional = qty * entry_price

        # Walk forward from bar after fill; evaluate exits in priority order.
        entry_ts = fill_ts
        exit_record = self._walk_exit(
            bars=bars,
            entry_ts=entry_ts,
            entry_price=entry_price,
            stop_price=stop_price,
        )
        if exit_record is None:
            # Should not happen (§1.7 guarantees EOD exit). Defensive fallback.
            return Skip(ts=signal_ts, reason="no_exit")

        exit_ts = exit_record["exit_ts"]
        exit_price = exit_record["exit_price"]
        exit_reason = exit_record["exit_reason"]
        exit_reason_detail = exit_record["exit_reason_detail"]

        pnl_dollars = (exit_price - entry_price) * qty
        pnl_r = pnl_dollars / self.config.r_dollars

        # MAE/MFE on (exit_price - entry_price) * qty basis
        held = bars.loc[entry_ts:exit_ts]
        # Use low for MAE, high for MFE
        lows = (held["low"] - entry_price) * qty
        highs = (held["high"] - entry_price) * qty
        mae = float(lows.min()) if not lows.empty else 0.0
        mfe = float(highs.max()) if not highs.empty else 0.0
        if mae > 0:
            mae = 0.0
        if mfe < 0:
            mfe = 0.0

        holding_bars = int(bars.index.get_loc(exit_ts) - bars.index.get_loc(entry_ts))
        fast_failure_flag = (exit_reason == "stop") and (holding_bars <= 3)

        equity_before = equity.equity

        trade = Trade(
            trade_id=make_trade_id(self.config.symbol, signal_ts.to_pydatetime(), self.config.run_id),
            run_id=self.config.run_id,
            schema_version=SCHEMA_VERSION,
            symbol=self.config.symbol,
            setup=self.setup.name,
            side="long",
            signal_ts=signal_ts.to_pydatetime(),
            entry_ts=entry_ts.to_pydatetime(),
            exit_ts=exit_ts.to_pydatetime(),
            entry_price=entry_price,
            stop_price=stop_price,
            exit_price=exit_price,
            exit_reason=exit_reason,
            r_dollars=self.config.r_dollars,
            risk_per_share=risk_per_share,
            qty=qty,
            notional_at_entry=notional,
            pnl_dollars=pnl_dollars,
            pnl_r=pnl_r,
            holding_bars=holding_bars,
            mae_dollars=mae,
            mfe_dollars=mfe,
            equity_before=equity_before,
            equity_after=equity_before + pnl_dollars,
            sequence_state_at_entry=None,
            sequence_state_at_exit=None,
            sequence_confidence_at_entry=None,
            amd_state_at_entry=None,
            amd_state_at_exit=None,
            amd_confidence_at_entry=None,
            classifier_alignment="both_silent",
            prompt_versions=dict(self.config.prompt_versions),
            entry_reason={
                "setup": self.setup.name,
                "triggers": ["breakout", "volume_ok", "above_vwap"],
                "signal_close": signal.signal_close,
                "or_high": signal.or_high,
                "vol_ratio": signal.vol_ratio,
                "vwap_at_signal": signal.vwap_at_signal,
            },
            exit_reason_detail=exit_reason_detail,
            mistake_flag=False,
            mistake_reason="",
            mistake_tags=[],
            fast_failure_flag=fast_failure_flag,
            notes="",
        )

        equity.apply_pnl(pnl_dollars, exit_ts=exit_ts.to_pydatetime(), trade_id=trade.trade_id)
        return trade

    # ------------------------------------------------------------------
    def _walk_exit(
        self,
        bars: pd.DataFrame,
        entry_ts: pd.Timestamp,
        entry_price: float,
        stop_price: float,
    ):
        """Evaluate §1.7 priority-ordered exits. Returns dict with exit details or None."""
        # Iterate bars strictly after entry bar.
        after = bars.loc[bars.index > entry_ts]
        if after.empty:
            return None

        for ts, row in after.iterrows():
            # §1.7 rule 1: stop hit (low <= stop_price)
            if float(row["low"]) <= stop_price:
                return {
                    "exit_ts": ts,
                    "exit_price": stop_price * EXIT_FRICTION,
                    "exit_reason": "stop",
                    "exit_reason_detail": {
                        "rule": "stop",
                        "stop_price": stop_price,
                        "bar_low": float(row["low"]),
                    },
                }

            # §1.7 rule 2: weak 5-min close.
            # Check only on 5-min boundary closes: ts.minute in {4,9,14,...} ⇒ the just-closed 5-min bar ends at ts.
            # We treat the 5-min bar as [ts-4min .. ts] inclusive.
            if self._is_5min_boundary(ts):
                window_start = ts - pd.Timedelta(minutes=4)
                window = bars.loc[window_start:ts]
                if len(window) == 5:
                    hi_5m = float(window["high"].max())
                    lo_5m = float(window["low"].min())
                    close_5m = float(window["close"].iloc[-1])
                    rng = hi_5m - lo_5m
                    if rng > 0:
                        cutoff = lo_5m + 0.25 * rng
                        if close_5m <= cutoff:
                            # Exit at next bar's open × 0.9997
                            next_ts = ts + pd.Timedelta(minutes=1)
                            if next_ts in bars.index:
                                next_open = float(bars.loc[next_ts, "open"])
                                return {
                                    "exit_ts": next_ts,
                                    "exit_price": next_open * EXIT_FRICTION,
                                    "exit_reason": "weak_close",
                                    "exit_reason_detail": {
                                        "rule": "weak_close",
                                        "bar_5m_close": close_5m,
                                        "bar_5m_low": lo_5m,
                                        "bar_5m_high": hi_5m,
                                        "bar_5m_range": rng,
                                        "bottom_25pct_cutoff": cutoff,
                                    },
                                }
                            # else fall through to next bar logic (edge of session)

            # §1.7 rule 3: session close — force flat at 15:55.
            if ts.time() >= EOD_FORCE_FLAT:
                # Exit at open of THIS bar (first bar at/after 15:55).
                return {
                    "exit_ts": ts,
                    "exit_price": float(row["open"]) * EXIT_FRICTION,
                    "exit_reason": "eod",
                    "exit_reason_detail": {
                        "rule": "eod",
                        "bar_open": float(row["open"]),
                    },
                }

        # If we somehow fall through (no stop, no weak_close, no EOD bar), use last bar.
        last_ts = after.index[-1]
        return {
            "exit_ts": last_ts,
            "exit_price": float(bars.loc[last_ts, "close"]) * EXIT_FRICTION,
            "exit_reason": "eod",
            "exit_reason_detail": {"rule": "eod", "fallback": True},
        }

    @staticmethod
    def _is_5min_boundary(ts: pd.Timestamp) -> bool:
        # 09:30, 09:31, ..., 09:34 is first 5-min block (closes at 09:34 inclusive).
        # A closing bar is one whose minute ≡ 4 mod 5 (34, 39, ..., 59, 04, 09, ...).
        return (ts.minute % 5) == 4
