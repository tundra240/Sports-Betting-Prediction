# ADR-0001: Two-loop architecture meeting only at DuckDB

## Status

Accepted

## Context

The system has two kinds of work with very different timing requirements. Data
ingestion, feature/state-matrix building, and GPU match simulation are
relatively expensive and only need to run hourly or daily — a fixture's team
state doesn't change minute to minute. Odds streaming, de-vigging, EV
filtering, Kelly sizing, and order placement, by contrast, need to react to a
market tick in well under a second, because the edge the system is trying to
capture disappears as the market moves toward it.

Running both as one process forces a bad compromise: either the fast path
blocks on slow analytical work, or the whole thing is over-engineered for
low-latency execution when 95% of the code (ingestion, feature building,
simulation) never needs to be.

## Decision

Split the system into two independently-run processes:

- **Slow loop** (scheduler-driven, e.g. APScheduler/cron): ingest worker →
  feature builder → GPU sim runner. Produces `raw_*`, `core_*`, `mart_*`, and
  `fair_odds` tables.
- **Fast loop** (a single asyncio event loop): odds stream → de-vig → EV
  filter → Kelly sizing → execution router. Reads the slow loop's most recent
  `fair_odds` snapshot and reacts to live market ticks.

The two loops never call into each other directly. They meet only at two
integration points: the DuckDB store (the slow loop's output is the fast
loop's input) and an in-memory pub/sub queue for lower-latency signalling
(`asyncio.Queue`, or Redis if the system is later distributed across
machines). Each module talks to the others only through the Pydantic
contracts in `footquant/contracts/`, never through direct imports of another
module's internals (see the module boundary rule in the README).

## Consequences

- Each loop can be deployed, restarted, and scaled independently — a stalled
  or crashed slow loop doesn't take fast-loop execution down with it, and
  vice versa.
- Because the slow loop's output is just rows in DuckDB, any stage of the
  pipeline can be replayed offline from stored data — this is what makes
  backtesting and calibration analysis (Brier score, log-loss, CLV) possible
  without re-running ingestion or simulation.
- The cost is staleness: the fast loop always trades against a `fair_odds`
  snapshot that is, at best, as fresh as the last slow-loop run. This is
  handled explicitly rather than ignored — see the staleness rejection rule
  in Module 4 of the roadmap (odds/sim snapshots older than a configurable
  threshold are discarded, not used).
- DuckDB is single-writer per file, so the two loops must not write to the
  same database file concurrently — see
  [ADR-0002](0002-duckdb-file-split.md).
