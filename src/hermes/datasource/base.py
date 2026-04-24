"""DataSource interface. CSV-first in MVP; pluggable for yfinance/Polygon/IBKR later."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


@dataclass
class SessionBars:
    """Per-symbol per-session bars + prior-day volume history."""

    symbol: str
    session_date: str  # YYYY-MM-DD (America/New_York)
    bars: pd.DataFrame  # tz-aware NY index, 1-min bars 09:30..15:59, cols [open, high, low, close, volume]
    volume_history: pd.DataFrame  # last 20 trading days, columns [day_index, total_volume]


class DataSource(ABC):
    @abstractmethod
    def load_session(self, symbol: str, session_date: str) -> SessionBars:  # pragma: no cover
        """Return one session's bars + volume history required for ORB volume baseline."""
        raise NotImplementedError

    @abstractmethod
    def list_sessions(self, symbol: str) -> list[str]:  # pragma: no cover
        """Return sorted list of available session dates for the symbol."""
        raise NotImplementedError
