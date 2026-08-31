# footquant

A quantitative football (EPL) match simulation and automated betting
execution engine. Full design spec, architecture, and module build guides
live in [`football-sim-build-roadmap.md`](football-sim-build-roadmap.md); the
task-by-task build checklist is [`TASKS.md`](TASKS.md) (see
[`GITHUB_SETUP.md`](GITHUB_SETUP.md) for importing it into GitHub issues).

## Setup

1. Install [`uv`](https://docs.astral.sh/uv/).
2. `uv sync` — installs Python 3.11 (uv downloads it automatically if it's
   not already on your machine) and all core + dev dependencies into
   `.venv/`.
   - GPU simulation work: `uv sync --extra gpu` on a machine with an NVIDIA
     GPU. This pulls in `cupy-cuda12x` plus its bundled CUDA Toolkit headers
     — no system-wide CUDA Toolkit install required, only a driver that
     supports CUDA 12.x.
   - Live Betfair execution (Phase 4 only): `uv sync --extra live`.
3. Copy `.env.example` to `.env` and fill in any API keys or credentials you
   have. `.env` is gitignored and is the *only* place secrets may live —
   never put them in `config/*.yaml` (see the module boundary / config
   section below).
4. Bootstrap the databases:
   ```
   uv run python scripts/run_migrations.py core
   uv run python scripts/run_migrations.py market
   ```

## Everyday commands

| Command | What it does |
|---|---|
| `uv run ruff check .` | Lint |
| `uv run ruff format .` | Format |
| `uv run mypy .` | Type check (strict) |
| `uv run pytest -m "not gpu"` | Tests, CPU-only |
| `uv run pytest` | Tests including GPU-marked ones (needs `--extra gpu` synced and a CUDA GPU) |
| `uv run python scripts/gpu_smoke_test.py` | Verify the CUDA/CuPy stack works on this machine |
| `uv run python scripts/run_migrations.py core\|market` | Apply pending DuckDB migrations |
| `uv run python scripts/archive_csvs.py` | Archive football-data.co.uk match CSVs to `data/football_data_co_uk/` |
| `uv run python scripts/load_matches.py` | Load the archived CSVs into `core.duckdb`'s `matches` table |
| `uv run python scripts/canonicalize_clubs.py` | Populate `club_alias` (raw team name -> canonical club ID) |
| `uv run python scripts/coverage_audit.py` | Write `docs/reports/column_coverage.md` |
| `uv run python scripts/data_quality_report.py` | Write `docs/reports/data_quality.md` |
| `uv run python scripts/devig_closing_odds.py` | De-vig closing prices (Pinnacle preferred, market average fallback) into `devigged_closing_odds` |
| `uv run python scripts/run_phase1_backtest.py` | Full walk-forward evaluation vs closing odds; writes `docs/reports/phase1_evaluation.md` |

CI (`.github/workflows/ci.yml`) runs lint, format check, type check, and the
CPU-only test suite on every push and pull request.

## Architecture

Two independent clocks meeting only at DuckDB — see
[ADR-0001](docs/adr/0001-two-loop-architecture.md):

- **Slow loop** (hourly/daily): ingestion → feature/state-matrix building →
  GPU match simulation.
- **Fast loop** (sub-second): odds streaming → de-vig → EV filtering → Kelly
  sizing → order execution.

Two separate DuckDB files — see
[ADR-0002](docs/adr/0002-duckdb-file-split.md):

- `data/core.duckdb` — ingestion, features, simulation output. Written only
  by the slow loop.
- `data/market.duckdb` — odds ticks, EV signals, the paper/live ledger.
  Written only by the fast loop.

DuckDB is single-writer per file; splitting by write pattern keeps the two
loops from contending with each other.

### Module boundary rule

`footquant/contracts/` is the only inter-module dependency allowed.
`data_pipeline`, `features`, `sim_engine`, `market_engine`, `execution`, and
`analytics` may each import from `footquant/contracts/` and from their own
subpackage — never from another module's internals. If module A needs
something module B produces, that thing gets a Pydantic contract in
`contracts/` and a DuckDB table; A reads the table, it doesn't import B's
code. `footquant/config.py` and `footquant/logging.py` are cross-cutting
infrastructure (like `contracts/`) and are exempt from this rule — every
module may import them directly.

This is what keeps each module independently runnable, testable, and
replayable from stored data alone — the "contracts over calls" principle in
the roadmap's design philosophy (§2.1).

## Repository layout

```
config/                    # settings.yaml, risk.yaml — no secrets, ever
docs/adr/                  # architecture decision records
footquant/
├── config.py              # pydantic-settings: Settings, RiskSettings
├── logging.py             # structlog JSON logging with run_id correlation
├── db/                    # migration runner
├── contracts/             # Pydantic v2 models — the only cross-module import
├── data_pipeline/         # Module 1
├── features/              # Module 2
├── sim_engine/            # Module 3 (CuPy kernels + CPU fallback)
├── market_engine/         # Module 4
├── execution/             # Module 5 (paper/ + live/)
└── analytics/             # calibration, PnL reports, CLV tracking
migrations/core/, migrations/market/   # plain-SQL migrations, one dir per DB
scripts/                   # gpu_smoke_test.py, run_migrations.py, etc.
tests/
notebooks/                 # exploration only, never imported by footquant/
```
