"""CSV-backed DataSource.

Expected CSV layout:
  data/
    <symbol>/
      <YYYY-MM-DD>.csv      # 1-min bars, columns: ts, open, high, low, close, volume
      volume_history.csv    # columns: day_index, total_volume (last 20 trading days)

ts column must be parseable as tz-aware America/New_York minute timestamps 09:30..15:59.
"""

from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from hermes.datasource.base import DataSource, SessionBars

NY = ZoneInfo("America/New_York")


class CSVDataSource(DataSource):
    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir)

    def load_session(self, symbol: str, session_date: str) -> SessionBars:
        sym_dir = self.base_dir / symbol.upper()
        bars_path = sym_dir / f"{session_date}.csv"
        vol_path = sym_dir / "volume_history.csv"
        if not bars_path.exists():
            raise FileNotFoundError(f"No bars at {bars_path}")
        df = pd.read_csv(bars_path)
        df["ts"] = pd.to_datetime(df["ts"])
        if df["ts"].dt.tz is None:
            df["ts"] = df["ts"].dt.tz_localize(NY)
        else:
            df["ts"] = df["ts"].dt.tz_convert(NY)
        df = df.set_index("ts").sort_index()
        cols_needed = {"open", "high", "low", "close", "volume"}
        missing = cols_needed - set(df.columns)
        if missing:
            raise ValueError(f"{bars_path} missing columns: {missing}")

        if vol_path.exists():
            vh = pd.read_csv(vol_path)
        else:
            raise FileNotFoundError(f"volume_history.csv not found at {vol_path}")

        return SessionBars(
            symbol=symbol.upper(),
            session_date=session_date,
            bars=df[["open", "high", "low", "close", "volume"]],
            volume_history=vh,
        )

    def list_sessions(self, symbol: str) -> list[str]:
        sym_dir = self.base_dir / symbol.upper()
        if not sym_dir.exists():
            return []
        dates = []
        for p in sym_dir.glob("*.csv"):
            if p.name == "volume_history.csv":
                continue
            dates.append(p.stem)
        return sorted(dates)
