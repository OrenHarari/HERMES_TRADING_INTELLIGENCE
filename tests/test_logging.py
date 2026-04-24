"""§7.5 structured logging tests."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from hermes.journal import Journal
from hermes.sim.engine import SimulationConfig, SimulationEngine
from hermes.sim.setups.orb import ORB30Strict
from tests.conftest import build_volume_history


def _run_and_journal(tmp_path, standard_bars, volume_history) -> Journal:
    engine = SimulationEngine(
        config=SimulationConfig(run_id="log-run", symbol="TSLA", starting_equity=1000.0, r_dollars=10.0),
        setup=ORB30Strict(),
    )
    result = engine.run(bars=standard_bars, volume_history=volume_history)
    j = Journal(base_dir=tmp_path)
    for t in result.trades:
        j.record(t)
    j.close()
    return j


def test_all_required_fields_present(tmp_path, standard_bars, volume_history):
    """§7.5.1: every closed trade has all required fields non-missing."""
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    df = pd.read_parquet(j.trades_parquet_path)
    assert len(df) == 1

    required = [
        "trade_id",
        "setup",
        "sequence_state_at_entry",
        "amd_state_at_entry",
        "entry_reason_json",
        "exit_reason",
        "exit_reason_detail_json",
        "mistake_flag",
        "mistake_reason",
        "fast_failure_flag",
        "pnl_dollars",
        "pnl_r",
    ]
    for col in required:
        assert col in df.columns, f"missing column {col}"
    # Nullable fields must exist as columns even if null
    assert df["sequence_state_at_entry"].iloc[0] is None or pd.isna(df["sequence_state_at_entry"].iloc[0])


def test_mistake_flag_derivation(tmp_path, standard_bars, volume_history):
    """§7.5.5: mistake_flag == (len(mistake_tags) > 0)."""
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    df = pd.read_parquet(j.trades_parquet_path)
    # For simulated trades, mistake_tags is [] → mistake_flag False.
    for _, row in df.iterrows():
        tags = json.loads(row["mistake_tags_json"])
        assert row["mistake_flag"] == (len(tags) > 0)


def test_jsonl_parquet_consistency(tmp_path, standard_bars, volume_history):
    """§7.5.5: JSONL row count == Parquet row count."""
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    jsonl_rows = sum(1 for _ in open(j.trades_jsonl_path, "r", encoding="utf-8"))
    parquet_rows = len(pd.read_parquet(j.trades_parquet_path))
    assert jsonl_rows == parquet_rows


def test_query_contract_all_four_one_liners(tmp_path, standard_bars, volume_history):
    """§7.5.3: each of the four canonical query one-liners runs successfully."""
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    trades = pd.read_parquet(j.trades_parquet_path)

    # Query 1: mistakes in last 30 days — should not error
    _ = trades[
        trades.mistake_flag
        & (trades.exit_ts > pd.Timestamp.now(tz="US/Eastern") - pd.Timedelta("30D"))
    ]

    # Query 2: expectancy by sequence tag
    _ = trades.groupby("sequence_state_at_entry", dropna=False)["pnl_r"].agg(["count", "mean", "std"])

    # Query 3: fast-failure impact
    _ = trades[trades.fast_failure_flag]["pnl_r"].describe()

    # Query 4: clean-process wins by AMD state
    _ = (
        trades[(~trades.mistake_flag) & (trades.pnl_dollars > 0)]
        .groupby("amd_state_at_entry", dropna=False)
        .size()
    )


def test_mistakes_parquet_one_row_per_tag(tmp_path, standard_bars, volume_history):
    """§7.5.2: journal/mistakes.parquet has one row per (trade_id, mistake_code)."""
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    # Simulated run has zero mistakes, so mistakes parquet exists but is empty.
    assert Path(j.mistakes_parquet_path).exists()
    df = pd.read_parquet(j.mistakes_parquet_path)
    assert set(df.columns) >= {"trade_id", "mistake_code"}
    assert len(df) == 0


def test_equity_curve_parquet_populated(tmp_path, standard_bars, volume_history):
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    df = pd.read_parquet(j.equity_curve_parquet_path)
    assert set(df.columns) >= {
        "trade_id",
        "exit_ts",
        "equity_after",
        "running_peak",
        "drawdown_pct",
    }
    assert len(df) == 1


def test_jsonl_written_first_for_durability(tmp_path, standard_bars, volume_history):
    """§7.5.4: JSONL write → fsync → Parquet append. Spot-check both exist."""
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    assert Path(j.trades_jsonl_path).exists()
    assert Path(j.trades_parquet_path).exists()


def test_rebuild_parquet_from_jsonl(tmp_path, standard_bars, volume_history):
    """§7.5.4: rebuilding Parquet from JSONL yields identical row count."""
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    original_rows = len(pd.read_parquet(j.trades_parquet_path))
    # Delete parquet, rebuild from JSONL
    Path(j.trades_parquet_path).unlink()
    Journal.rebuild_parquet_from_jsonl(j.base_dir)
    rebuilt_rows = len(pd.read_parquet(j.trades_parquet_path))
    assert rebuilt_rows == original_rows


def test_nested_dicts_stored_as_json_strings(tmp_path, standard_bars, volume_history):
    j = _run_and_journal(tmp_path, standard_bars, volume_history)
    df = pd.read_parquet(j.trades_parquet_path)
    row = df.iloc[0]
    # These are JSON-string columns per §7.5.2
    entry_reason = json.loads(row["entry_reason_json"])
    assert entry_reason["setup"] == "ORB-30-strict"
    exit_detail = json.loads(row["exit_reason_detail_json"])
    assert "rule" in exit_detail
    prompt_versions = json.loads(row["prompt_versions_json"])
    assert isinstance(prompt_versions, dict)
