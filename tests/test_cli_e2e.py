"""End-to-end smoke test: generate synthetic CSVs → run CLI → verify journal."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from hermes.sim.run import main as cli_main
from tests.conftest import build_synthetic_session, build_volume_history


def _write_session_csv(base: Path, symbol: str, date: str, bars: pd.DataFrame) -> None:
    sym_dir = base / symbol.upper()
    sym_dir.mkdir(parents=True, exist_ok=True)
    out = bars.reset_index().rename(columns={"ts": "ts"})
    out["ts"] = out["ts"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    out.to_csv(sym_dir / f"{date}.csv", index=False)


def _write_volume_history(base: Path, symbol: str, avg: float) -> None:
    sym_dir = base / symbol.upper()
    sym_dir.mkdir(parents=True, exist_ok=True)
    build_volume_history(avg).to_csv(sym_dir / "volume_history.csv", index=False)


def test_cli_runs_one_session_and_writes_journal(tmp_path, standard_session_spec):
    data_dir = tmp_path / "data"
    journal_dir = tmp_path / "journal" / "e2e"
    bars = build_synthetic_session(standard_session_spec)
    _write_session_csv(data_dir, "TSLA", standard_session_spec.date, bars)
    _write_volume_history(data_dir, "TSLA", 85_000.0)

    rc = cli_main(
        [
            "--symbol", "TSLA",
            "--from", standard_session_spec.date,
            "--to", standard_session_spec.date,
            "--data-dir", str(data_dir),
            "--journal-dir", str(journal_dir),
        ]
    )
    assert rc == 0
    # Journal artifacts exist and are non-empty
    trades = pd.read_parquet(journal_dir / "trades.parquet")
    assert len(trades) == 1
    assert trades.iloc[0]["setup"] == "ORB-30-strict"
    assert (journal_dir / "trades.jsonl").stat().st_size > 0
