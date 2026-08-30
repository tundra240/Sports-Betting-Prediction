# ADR-0002: Separate DuckDB files for core data and market ticks

## Status

Accepted

## Context

DuckDB is single-writer per database file: only one process (or connection)
can hold a write lock at a time. The two-loop architecture in
[ADR-0001](0001-two-loop-architecture.md) means two independent processes —
the slow loop and the fast loop — write to the store on their own schedules.
The slow loop writes ingestion/feature/simulation output at most hourly; the
fast loop writes odds ticks and ledger updates continuously while the market
is live. If both wrote to one file, the fast loop's sub-second write cadence
would routinely contend with (and be blocked by) the slow loop's writes, and
vice versa.

## Decision

Use two separate DuckDB files, split by write pattern rather than by module:

- `data/core.duckdb` — ingestion (`raw_*`, `core_*`), feature/state-matrix
  output (`mart_*`), and simulation results (`fair_odds`). Written by the
  slow loop only.
- `data/market.duckdb` — odds ticks, EV signals, and the paper/live ledger
  tables (`orders`, `fills`, `settlements`). Written by the fast loop only.

Each file gets its own `schema_version` table and its own migration
directory (`migrations/core/`, `migrations/market/`), applied by
`scripts/run_migrations.py <core|market>` via the shared runner in
`footquant/db/migrate.py`. Paths are configured through `Settings`
(`core_duckdb_path`, `market_duckdb_path`) rather than hardcoded, so tests
and alternate deployments can point elsewhere.

## Consequences

- The slow and fast loops never lock against each other, which is the whole
  point — this only works as long as each loop writes exclusively to its own
  file. Cross-loop reads (e.g., the fast loop reading the slow loop's latest
  `fair_odds` snapshot) are fine; cross-loop writes are not and should be
  treated as a bug if they ever show up.
- Backtesting/calibration queries that need both fixture outcomes and market
  ticks together (e.g., CLV analysis) must join across two files. DuckDB
  supports attaching a second database to a connection
  (`ATTACH 'market.duckdb' AS market`), so this is a query-time concern, not
  a schema one.
- Two files means two things to back up and restore, and two migration
  directories to keep straight — a minor operational cost against the
  concurrency win.
