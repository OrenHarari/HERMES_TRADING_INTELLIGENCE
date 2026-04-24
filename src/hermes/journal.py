"""§7.5 Structured per-trade logging.

Dual store:
- journal/trades.jsonl   — append-only audit mirror (written first, fsynced)
- journal/trades.parquet — columnar query surface (rebuilt from JSONL if corrupt)
- journal/mistakes.parquet — one row per (trade_id, mistake_code)
- journal/equity_curve.parquet — one row per closed trade

Nested dicts in the Parquet trade table are serialized as JSON strings
(columns suffixed `_json`) per §7.5.2.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, fields
from datetime import datetime
from pathlib import Path
from typing import Iterable

import pandas as pd

from hermes.trade import Trade


def _json_default(o):
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, pd.Timestamp):
        return o.isoformat()
    raise TypeError(f"not JSON serializable: {type(o)}")


def _trade_to_row(t: Trade) -> dict:
    d = asdict(t)
    # Nested → JSON strings
    for k in ("entry_reason", "exit_reason_detail", "prompt_versions"):
        d[f"{k}_json"] = json.dumps(d.pop(k), default=_json_default, sort_keys=True)
    d["mistake_tags_json"] = json.dumps(d.pop("mistake_tags"), default=_json_default)
    return d


def _trade_to_jsonl(t: Trade) -> str:
    d = asdict(t)
    return json.dumps(d, default=_json_default, sort_keys=False)


class Journal:
    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.trades_jsonl_path = self.base_dir / "trades.jsonl"
        self.trades_parquet_path = self.base_dir / "trades.parquet"
        self.mistakes_parquet_path = self.base_dir / "mistakes.parquet"
        self.equity_curve_parquet_path = self.base_dir / "equity_curve.parquet"
        self._trade_rows: list[dict] = []
        self._mistake_rows: list[dict] = []
        self._equity_rows: list[dict] = []

    def record(self, trade: Trade) -> None:
        # §7.5.4 Write JSONL first, then fsync, then stage Parquet row.
        with open(self.trades_jsonl_path, "a", encoding="utf-8") as f:
            f.write(_trade_to_jsonl(trade) + "\n")
            f.flush()
            try:
                os.fsync(f.fileno())
            except (OSError, AttributeError):
                pass

        self._trade_rows.append(_trade_to_row(trade))
        for code in trade.mistake_tags:
            self._mistake_rows.append({"trade_id": trade.trade_id, "mistake_code": code})
        self._equity_rows.append(
            {
                "trade_id": trade.trade_id,
                "exit_ts": trade.exit_ts,
                "equity_after": trade.equity_after,
                "running_peak": None,   # filled on close() once all trades are known
                "drawdown_pct": None,
            }
        )

    def close(self) -> None:
        trades_df = pd.DataFrame(self._trade_rows)
        trades_df.to_parquet(self.trades_parquet_path, index=False)

        mistakes_df = pd.DataFrame(
            self._mistake_rows, columns=["trade_id", "mistake_code"]
        )
        mistakes_df.to_parquet(self.mistakes_parquet_path, index=False)

        # Compute running peak + drawdown over the recorded equity timeline.
        eq_df = pd.DataFrame(self._equity_rows)
        if not eq_df.empty:
            eq_df = eq_df.sort_values("exit_ts").reset_index(drop=True)
            eq_df["running_peak"] = eq_df["equity_after"].cummax()
            eq_df["drawdown_pct"] = (eq_df["running_peak"] - eq_df["equity_after"]) / eq_df[
                "running_peak"
            ].replace(0, pd.NA)
            eq_df["drawdown_pct"] = eq_df["drawdown_pct"].fillna(0.0).astype(float)
        else:
            eq_df = pd.DataFrame(
                columns=["trade_id", "exit_ts", "equity_after", "running_peak", "drawdown_pct"]
            )
        eq_df.to_parquet(self.equity_curve_parquet_path, index=False)

    # ------------------------------------------------------------------
    @classmethod
    def rebuild_parquet_from_jsonl(cls, base_dir: str | Path) -> None:
        """§7.5.4: JSONL is source of truth; Parquet can be rebuilt."""
        base = Path(base_dir)
        jsonl = base / "trades.jsonl"
        if not jsonl.exists():
            raise FileNotFoundError(jsonl)
        rows: list[dict] = []
        mistake_rows: list[dict] = []
        eq_rows: list[dict] = []
        with open(jsonl, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                # Reconstruct the Parquet row form
                row = dict(obj)
                for k in ("entry_reason", "exit_reason_detail", "prompt_versions"):
                    row[f"{k}_json"] = json.dumps(row.pop(k), sort_keys=True)
                row["mistake_tags_json"] = json.dumps(row.pop("mistake_tags"))
                rows.append(row)
                for code in obj.get("mistake_tags", []):
                    mistake_rows.append({"trade_id": obj["trade_id"], "mistake_code": code})
                eq_rows.append(
                    {
                        "trade_id": obj["trade_id"],
                        "exit_ts": obj["exit_ts"],
                        "equity_after": obj["equity_after"],
                    }
                )
        pd.DataFrame(rows).to_parquet(base / "trades.parquet", index=False)
        pd.DataFrame(mistake_rows, columns=["trade_id", "mistake_code"]).to_parquet(
            base / "mistakes.parquet", index=False
        )
        eq_df = pd.DataFrame(eq_rows)
        if not eq_df.empty:
            eq_df = eq_df.sort_values("exit_ts").reset_index(drop=True)
            eq_df["running_peak"] = eq_df["equity_after"].cummax()
            eq_df["drawdown_pct"] = (
                eq_df["running_peak"] - eq_df["equity_after"]
            ) / eq_df["running_peak"].replace(0, pd.NA)
            eq_df["drawdown_pct"] = eq_df["drawdown_pct"].fillna(0.0).astype(float)
        else:
            eq_df = pd.DataFrame(
                columns=["trade_id", "exit_ts", "equity_after", "running_peak", "drawdown_pct"]
            )
        eq_df.to_parquet(base / "equity_curve.parquet", index=False)
