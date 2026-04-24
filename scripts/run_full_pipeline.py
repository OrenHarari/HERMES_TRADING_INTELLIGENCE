from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

RAW_DIR = Path("data/raw")
TRADES_JSONL = Path("journal/trades.jsonl")
REQUIRED_FIELDS = {"pnl_R", "sequence_value", "amd_value", "combined_value", "agreement"}


def _ensure_data() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    existing = sorted(RAW_DIR.glob("*.csv"))
    if existing:
        print(f"Using existing raw files: {len(existing)}")
        return
    cmd = [sys.executable, "data/data_loader.py"]
    subprocess.run(cmd, check=True)
    downloaded = sorted(RAW_DIR.glob("*.csv"))
    if not downloaded:
        raise RuntimeError("No raw data files were downloaded.")
    print(f"Downloaded raw files: {len(downloaded)}")


def _validate_trades() -> None:
    if not TRADES_JSONL.exists():
        raise FileNotFoundError(f"Trades file not found: {TRADES_JSONL}")

    with open(TRADES_JSONL, "r", encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    if not lines:
        raise RuntimeError(f"Trades file is empty: {TRADES_JSONL}")

    sample = json.loads(lines[0])
    missing = sorted(REQUIRED_FIELDS - set(sample.keys()))
    if missing:
        raise RuntimeError(f"Trades validation failed, missing fields: {missing}")
    print(f"Trades validated: {len(lines)} rows")


def _run_edge_analysis() -> None:
    cmd = [sys.executable, "analysis/edge_analysis.py", "--input", str(TRADES_JSONL)]
    subprocess.run(cmd, check=True)


def main() -> int:
    print("[1/4] Loading data...")
    _ensure_data()

    print("[2/4] Running simulation...")
    subprocess.run([sys.executable, "scripts/run_simulation.py"], check=True)

    print("[3/4] Validating trades...")
    _validate_trades()

    print("[4/4] Running edge analysis...")
    _run_edge_analysis()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
