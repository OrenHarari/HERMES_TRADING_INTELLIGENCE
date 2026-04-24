from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


BIN_EDGES = [0.0, 0.3, 0.5, 0.7, 1.000001]
BIN_LABELS = ["0.0-0.3", "0.3-0.5", "0.5-0.7", "0.7-1.0"]


def _resolve_input(path_str: str) -> Path:
    p = Path(path_str)
    if p.is_dir():
        parquet = p / "trades.parquet"
        jsonl = p / "trades.jsonl"
        if parquet.exists():
            return parquet
        if jsonl.exists():
            return jsonl
        raise FileNotFoundError(f"No trades.parquet or trades.jsonl in {p}")

    if p.exists():
        return p

    # Convenience fallback for default invocation with missing parquet.
    if p.name == "trades.parquet":
        jsonl_fallback = p.with_suffix(".jsonl")
        if jsonl_fallback.exists():
            return jsonl_fallback
    raise FileNotFoundError(p)


def _load_trades(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    if path.suffix.lower() == ".jsonl":
        return pd.read_json(path, lines=True)
    raise ValueError(f"Unsupported input format: {path.suffix}")


def _pick_pnl_column(df: pd.DataFrame) -> str:
    for col in ("pnl_R", "pnl_r"):
        if col in df.columns:
            return col
    raise KeyError("Missing pnl column: expected one of ['pnl_R', 'pnl_r']")


def _bucket_table(df: pd.DataFrame, signal_col: str, pnl_col: str) -> pd.DataFrame:
    if signal_col not in df.columns:
        raise KeyError(f"Missing signal column: {signal_col}")
    work = df[[signal_col, pnl_col]].copy()
    work = work.dropna(subset=[signal_col, pnl_col])
    work = work[(work[signal_col] >= 0.0) & (work[signal_col] <= 1.0)]

    work["BIN"] = pd.cut(
        work[signal_col],
        bins=BIN_EDGES,
        labels=BIN_LABELS,
        include_lowest=True,
        right=True,
    )
    grouped = work.groupby("BIN", observed=False)[pnl_col]
    out = grouped.agg(
        trade_count="count",
        avg_R="mean",
        total_PnL="sum",
    ).reset_index()
    out["win_rate"] = grouped.apply(lambda s: (s > 0).mean() if len(s) else 0.0).to_numpy()
    out["win_rate"] = out["win_rate"] * 100.0
    return out[["BIN", "trade_count", "win_rate", "avg_R", "total_PnL"]]


def _high_signal_filter_table(df: pd.DataFrame, pnl_col: str) -> pd.DataFrame:
    needed = {"combined_value", "agreement"}
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise KeyError(f"Missing signal columns: {missing}")

    work = df[["combined_value", "agreement", pnl_col]].copy()
    work = work.dropna(subset=["combined_value", "agreement", pnl_col])
    work = work[
        (work["combined_value"] >= 0.0)
        & (work["combined_value"] <= 1.0)
        & (work["agreement"] >= 0.0)
        & (work["agreement"] <= 1.0)
    ]
    work["FILTER"] = work.apply(
        lambda r: "combined>0.7+agr>0.7"
        if (r["combined_value"] > 0.7 and r["agreement"] > 0.7)
        else "others",
        axis=1,
    )

    grouped = work.groupby("FILTER")[pnl_col]
    out = grouped.agg(
        trade_count="count",
        avg_R="mean",
        total_PnL="sum",
    ).reset_index()
    out["win_rate"] = grouped.apply(lambda s: (s > 0).mean() if len(s) else 0.0).to_numpy()
    out["win_rate"] = out["win_rate"] * 100.0
    out = out[["FILTER", "trade_count", "win_rate", "avg_R", "total_PnL"]]

    ordered = ["combined>0.7+agr>0.7", "others"]
    out["FILTER"] = pd.Categorical(out["FILTER"], categories=ordered, ordered=True)
    out = out.sort_values("FILTER").reset_index(drop=True)
    return out


def _print_table(title: str, df: pd.DataFrame, first_col: str) -> None:
    print(f"\n{title}")
    header = f"{first_col:<14} {'COUNT':>7} {'WIN%':>7} {'AVG_R':>8} {'TOTAL_PNL':>11}"
    print(header)
    for _, row in df.iterrows():
        print(
            f"{str(row[first_col]):<14} "
            f"{int(row['trade_count']):>7} "
            f"{row['win_rate']:>6.2f}% "
            f"{row['avg_R']:>8.3f} "
            f"{row['total_PnL']:>11.3f}"
        )


def _summary_from_filter_table(df: pd.DataFrame) -> str:
    high = df[df["FILTER"] == "combined>0.7+agr>0.7"]
    other = df[df["FILTER"] == "others"]
    if high.empty or other.empty:
        return (
            "No edge detected\n"
            "One of the filter groups is empty, so comparison is not reliable.\n"
            "Collect more trades to evaluate high-signal vs others."
        )

    high_avg = float(high["avg_R"].iloc[0])
    other_avg = float(other["avg_R"].iloc[0])
    high_win = float(high["win_rate"].iloc[0])
    other_win = float(other["win_rate"].iloc[0])

    edge = high_avg > other_avg and high_win > other_win
    if edge:
        return (
            "Edge detected\n"
            f"High-signal group shows stronger expectancy ({high_avg:.3f} vs {other_avg:.3f}) "
            f"and higher win-rate ({high_win:.2f}% vs {other_win:.2f}%).\n"
            "This suggests combined signal + agreement aligns with better outcomes."
        )
    return (
        "No edge detected\n"
        f"High-signal group does not beat others on both expectancy ({high_avg:.3f} vs {other_avg:.3f}) "
        f"and win-rate ({high_win:.2f}% vs {other_win:.2f}%).\n"
        "Current data does not show robust advantage for the high-signal filter."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Step 4 edge analysis by signal buckets.")
    parser.add_argument(
        "--input",
        default="journal/trades.parquet",
        help="Path to trades.parquet, trades.jsonl, or containing journal directory.",
    )
    args = parser.parse_args()

    input_path = _resolve_input(args.input)
    df = _load_trades(input_path)
    pnl_col = _pick_pnl_column(df)

    combined_tbl = _bucket_table(df, "combined_value", pnl_col)
    sequence_tbl = _bucket_table(df, "sequence_value", pnl_col)
    amd_tbl = _bucket_table(df, "amd_value", pnl_col)
    filter_tbl = _high_signal_filter_table(df, pnl_col)

    _print_table("COMBINED BINS:", combined_tbl, "BIN")
    _print_table("SEQUENCE BINS:", sequence_tbl, "BIN")
    _print_table("AMD BINS:", amd_tbl, "BIN")
    _print_table("HIGH SIGNAL FILTER:", filter_tbl, "FILTER")
    print("\nCONCLUSION:")
    print(_summary_from_filter_table(filter_tbl))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
