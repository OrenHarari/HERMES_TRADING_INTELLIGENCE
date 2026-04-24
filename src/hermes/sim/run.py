"""End-to-end simulation runner.

Usage:
  python -m hermes.sim.run --symbol TSLA --from 2026-03-01 --to 2026-03-31 \
      --data-dir data --journal-dir journal/run-YYYYMMDD-HHMM

CSV layout expected under --data-dir (see hermes.datasource.csv_source):
  data/<SYMBOL>/<YYYY-MM-DD>.csv
  data/<SYMBOL>/volume_history.csv
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import datetime
from pathlib import Path

from hermes.datasource import CSVDataSource
from hermes.evaluation.stats import expectancy_per_r, compute_mar
from hermes.journal import Journal
from hermes.prompts_loader import prompt_versions
from hermes.sim.engine import SimulationConfig, SimulationEngine
from hermes.sim.setups.orb import ORB30Strict


def _between(dates: list[str], start: str, end: str) -> list[str]:
    return [d for d in dates if start <= d <= end]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--symbol", required=True)
    p.add_argument("--from", dest="from_date", required=True, help="YYYY-MM-DD")
    p.add_argument("--to", dest="to_date", required=True, help="YYYY-MM-DD")
    p.add_argument("--data-dir", default="data")
    p.add_argument("--journal-dir", default=None)
    p.add_argument("--starting-equity", type=float, default=1000.0)
    p.add_argument("--r-dollars", type=float, default=10.0)
    args = p.parse_args(argv)

    ds = CSVDataSource(args.data_dir)
    sessions = _between(ds.list_sessions(args.symbol), args.from_date, args.to_date)
    if not sessions:
        print(f"No sessions found for {args.symbol} in [{args.from_date}, {args.to_date}]", file=sys.stderr)
        return 2

    run_id = f"{args.symbol}-{datetime.utcnow().strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
    jdir = Path(args.journal_dir) if args.journal_dir else Path("journal") / run_id
    journal = Journal(base_dir=jdir)
    cfg = SimulationConfig(
        run_id=run_id,
        symbol=args.symbol,
        starting_equity=args.starting_equity,
        r_dollars=args.r_dollars,
        prompt_versions=prompt_versions(),
    )

    trades_all: list = []
    for date in sessions:
        sb = ds.load_session(args.symbol, date)
        engine = SimulationEngine(config=cfg, setup=ORB30Strict())
        # Per-session equity is NOT reset; we accumulate across sessions via journal.
        # For MVP simplicity we run the engine fresh each session using the CURRENT equity from the journal.
        if trades_all:
            cfg.starting_equity = trades_all[-1].equity_after
            engine = SimulationEngine(config=cfg, setup=ORB30Strict())
        result = engine.run(bars=sb.bars, volume_history=sb.volume_history)
        for t in result.trades:
            journal.record(t)
            trades_all.append(t)
    journal.close()

    n = len(trades_all)
    if n == 0:
        print(f"Run {run_id}: 0 trades. Journal at {jdir}")
        return 0

    pnl_rs = [t.pnl_r for t in trades_all]
    expectancy = expectancy_per_r(pnl_rs)
    final_equity = trades_all[-1].equity_after
    return_pct = (final_equity - args.starting_equity) / args.starting_equity

    print(f"Run:              {run_id}")
    print(f"Sessions:         {len(sessions)}")
    print(f"Closed trades:    {n}")
    print(f"Starting equity:  ${args.starting_equity:.2f}")
    print(f"Final equity:     ${final_equity:.2f}")
    print(f"Return:           {return_pct * 100:.2f}%")
    print(f"Expectancy/R:     {expectancy:.3f} R")
    print(f"Journal:          {jdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
