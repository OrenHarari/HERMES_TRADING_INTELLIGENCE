from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd

from hermes import orchestrator
from hermes.journal import Journal
from hermes.sim.engine import SimulationConfig, SimulationEngine
from hermes.sim.setups.orb import ORB30Strict
from hermes.trade import Trade


RAW_DIR = Path("data/raw")
JOURNAL_DIR = Path("journal")


def _load_raw_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{path} missing columns: {missing}")
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert("America/New_York")
    df = df.rename(columns={"timestamp": "ts"}).set_index("ts").sort_index()
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close", "volume"])
    # Keep regular session only.
    df = df.between_time("09:30", "15:59")
    return df[["open", "high", "low", "close", "volume"]]


def _volume_history(bars: pd.DataFrame) -> pd.DataFrame:
    per_day = bars.groupby(bars.index.date)["volume"].sum().astype(float).reset_index(drop=True)
    if per_day.empty:
        per_day = pd.Series([1_000_000.0], dtype=float)
    return pd.DataFrame({"day_index": list(range(len(per_day))), "total_volume": per_day.to_numpy()})


def _expand_to_1m(bars: pd.DataFrame) -> pd.DataFrame:
    if bars.empty:
        return bars
    step = bars.index.to_series().diff().dropna().median()
    if pd.isna(step) or step <= pd.Timedelta(minutes=1):
        return bars

    expanded: list[pd.DataFrame] = []
    for _, day_df in bars.groupby(bars.index.date):
        minute_idx = pd.date_range(day_df.index.min(), day_df.index.max(), freq="1min", tz=day_df.index.tz)
        up = day_df.reindex(minute_idx).ffill()
        up["volume"] = up["volume"] / max(int(step / pd.Timedelta(minutes=1)), 1)
        expanded.append(up)
    out = pd.concat(expanded).sort_index()
    return out[["open", "high", "low", "close", "volume"]]


def _enrich_trade(trade: Trade, bars: pd.DataFrame) -> dict:
    signal_ts = pd.Timestamp(trade.signal_ts)
    sub = bars.loc[bars.index <= signal_ts].tail(20)
    bar_dicts = [
        {
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
            "volume": float(r["volume"]),
        }
        for _, r in sub.iterrows()
    ]
    sig = orchestrator.classify(bars=bar_dicts, context=None)
    if isinstance(sig, dict):
        sequence_value = float(sig.get("sequence_value", 0.5))
        amd_value = float(sig.get("amd_value", 0.5))
        combined_value = float(sig.get("combined_value", (sequence_value + amd_value) * 0.5))
        agreement = float(sig.get("agreement", 1.0 - abs(sequence_value - amd_value)))
    else:
        sequence_value = 0.5
        amd_value = 0.5
        combined_value = 0.5
        agreement = 1.0
    return {
        "trade_id": trade.trade_id,
        "symbol": trade.symbol,
        "signal_ts": trade.signal_ts,
        "entry_ts": trade.entry_ts,
        "exit_ts": trade.exit_ts,
        "pnl_R": float(trade.pnl_r),
        "sequence_value": sequence_value,
        "amd_value": amd_value,
        "combined_value": combined_value,
        "agreement": agreement,
    }


def run() -> int:
    if not RAW_DIR.exists():
        raise FileNotFoundError(f"Raw data directory not found: {RAW_DIR}")

    run_id = f"step4-{datetime.utcnow().strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
    journal = Journal(base_dir=JOURNAL_DIR)
    setup = ORB30Strict()
    enriched_rows: list[dict] = []

    for csv_file in sorted(RAW_DIR.glob("*.csv")):
        symbol = csv_file.stem.split("_")[0].upper()
        bars = _expand_to_1m(_load_raw_csv(csv_file))
        vh = _volume_history(bars)
        cfg = SimulationConfig(run_id=run_id, symbol=symbol, starting_equity=1000.0, r_dollars=10.0)

        for session_date, session_bars in bars.groupby(bars.index.date):
            engine = SimulationEngine(config=cfg, setup=setup)
            result = engine.run(bars=session_bars, volume_history=vh)
            for t in result.trades:
                journal.record(t)
                enriched_rows.append(_enrich_trade(t, session_bars))
                cfg.starting_equity = t.equity_after

    journal.close()

    enriched_path = JOURNAL_DIR / "trades.parquet"
    pd.DataFrame(enriched_rows).to_parquet(enriched_path, index=False)

    jsonl_path = JOURNAL_DIR / "trades.jsonl"
    with open(jsonl_path, "w", encoding="utf-8") as f:
        for row in enriched_rows:
            payload = dict(row)
            for k in ("signal_ts", "entry_ts", "exit_ts"):
                payload[k] = pd.Timestamp(payload[k]).isoformat()
            f.write(json.dumps(payload) + "\n")

    print(f"Processed files: {len(list(RAW_DIR.glob('*.csv')))}")
    print(f"Trades written: {len(enriched_rows)}")
    print(f"Parquet: {enriched_path}")
    print(f"JSONL:   {jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
