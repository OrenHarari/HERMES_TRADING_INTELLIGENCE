# Hermes Trading Intelligence

Modular, testable, learning-based intraday trading research and simulation system.

**Status:** MVP Step 1 — Simulation engine + journaling + evaluation.
**Spec:** `C:/Users/Oren/.windsurf/plans/hermes-mvp-definitions-e57cab.md` (v1.0.0, frozen).
**Architecture:** `C:/Users/Oren/.windsurf/plans/hermes-mvp-system-design-e57cab.md`.

## Architecture invariants (do not violate)

- Four prompts, four files, four boundaries:
  - `prompts/master.md` — Master Controller
  - `prompts/sequence.md` — Sequence Classifier
  - `prompts/amd.md` — AMD Classifier
  - `prompts/orchestration.md` — Adaptive Orchestration Policy
- `src/hermes/sequence.py` imports nothing from `amd.py` or `master.py`.
- `src/hermes/amd.py` imports nothing from `sequence.py` or `master.py`.
- `src/hermes/orchestrator.py` is the only module that imports both classifiers.
- `src/hermes/master.py` calls classifiers only through the orchestrator.
- Classifiers **tag but do not gate** in MVP — we collect baseline vs lift honestly.

## Layout

```
prompts/               # verbatim prompt files (versioned by file hash)
src/hermes/
  trade.py             # §2 Trade dataclass + validators
  datasource/          # CSV-first, pluggable
  sim/                 # §1 ORB engine + §3 capital tracking
  journal.py           # §7.5 dual-store (Parquet + JSONL)
  evaluation/          # §4 signal/noise, §5 aggregators, §6 ranking
  prompts_loader.py
  master.py sequence.py amd.py orchestrator.py  # LLM wrappers (thin in MVP)
tests/
data/                  # user CSVs (gitignored)
journal/               # run outputs (gitignored)
reports/               # eval reports (gitignored)
```

## Install (editable)

```powershell
pip install -e ".[dev]"
```

## Run tests

```powershell
pytest
```

## Run a simulation (placeholder entry point after Step 1 complete)

```powershell
python -m hermes.sim.run --symbol TSLA --from 2026-03-01 --to 2026-03-31 --data-dir data
```

## MVP scope

- Setup: **ORB-30-strict** only (long-only).
- Starting capital: $1000, fixed R = $10 per trade.
- Friction: 6 bps round-trip (1 bps comm + 2 bps slip per side).
- No classifier wiring in Step 1 — orchestrator attaches null classifier tags to every trade so the schema is stable; classifiers (Sequence, AMD) turn on in Steps 4–5.
