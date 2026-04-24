from __future__ import annotations

from pathlib import Path

import pandas as pd
import yfinance as yf


SYMBOLS = ["AMD", "MSFT"]
TIMEFRAMES = ["5m", "15m"]
LOOKBACK_DAYS = 30


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    out = df.reset_index()
    ts_col = "Datetime" if "Datetime" in out.columns else "Date"
    out = out.rename(
        columns={
            ts_col: "timestamp",
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Volume": "volume",
        }
    )
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True)
    return out[["timestamp", "open", "high", "low", "close", "volume"]].dropna()


def fetch_all(output_dir: str | Path = "data/raw") -> list[Path]:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    saved: list[Path] = []
    for symbol in SYMBOLS:
        for timeframe in TIMEFRAMES:
            df = yf.download(
                tickers=symbol,
                period=f"{LOOKBACK_DAYS}d",
                interval=timeframe,
                auto_adjust=False,
                progress=False,
                threads=False,
            )
            if df.empty:
                continue
            norm = _normalize(df)
            target = out_dir / f"{symbol}_{timeframe}.csv"
            norm.to_csv(target, index=False)
            saved.append(target)
    return saved


if __name__ == "__main__":
    files = fetch_all()
    print(f"Saved {len(files)} files")
    for p in files:
        print(p)
