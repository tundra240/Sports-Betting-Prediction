# Quantitative Football Simulation & Automated Execution Engine
## Detailed Build Prompt, Architecture & Roadmap

---

## Part 1 — Master Build Prompt

Use this as the seed prompt for an AI coding agent (Claude Code, etc.) or as the opening brief for a developer. It condenses the full spec into an actionable instruction set.

> **PROMPT:**
>
> Build a modular Python 3.11+ quantitative football modelling system with five decoupled packages under a single monorepo (`footquant/`): `data_pipeline`, `features`, `sim_engine`, `market_engine`, and `execution`. The system ingests EPL match/event data asynchronously into DuckDB, transforms it into per-team/per-player state-vector matrices with Polars, runs 100,000 parallel Markov-chain Monte Carlo match simulations on an RTX 3060 using CuPy (target: <1.5s per fixture batch), de-vigs live exchange odds (multiplicative + Shin's method), flags markets with EV ≥ +3%, sizes stakes with fractional Kelly (0.25K–0.50K), and routes orders to a custom paper-trading ledger that simulates commission (2% net winnings), liquidity constraints, and slippage delays before settlement against ingested full-time results.
>
> Constraints:
> - All inter-module contracts defined as Pydantic v2 models; no module imports another's internals — only its public schema + interface.
> - GPU kernels must be branch-free (vectorized masks instead of if/else); team state matrices stay resident in VRAM; only scalar reductions cross the PCIe bus.
> - Every simulated probability, identified edge, order, and settlement is logged to DuckDB with timestamps for later calibration analysis (Brier score, log-loss, closing-line-value).
> - Live execution (Betfair API) is gated behind a config flag defaulting to paper mode, with hardcoded daily stop-loss, per-bet liability cap, rate limiter, and stale-odds rejection (>2s old quotes discarded).
> - Deliver in phases: (1) async ingestor + Poisson baseline, (2) GPU Markov-MC engine benchmarked at 100k runs, (3) odds streaming + de-vig + 30-day paper trial, (4) exchange auth + low-stake live mode.
>
> Start with Phase 1. Scaffold the repo, write the Pydantic contracts for all five modules first, then implement the ingestor.

---

## Part 2 — System Architecture

### 2.1 Design philosophy

The system is an **event-driven pipeline with a pull-based analytical core**. Data flows one direction (ingest → features → simulate → compare → execute), but each module is independently runnable and testable via its DuckDB-backed contract tables. This means:

- **Contracts over calls.** Modules communicate through typed schemas (Pydantic models mirrored as DuckDB tables), not direct function imports. You can replay any stage from stored data.
- **Two clocks.** A *slow loop* (hourly/daily: data ingestion, feature refresh, pre-match simulation) and a *fast loop* (sub-second: odds streaming, EV filtering, order placement). Keep them in separate processes; they meet only at the DuckDB store and an in-memory pub/sub queue (asyncio.Queue or Redis if you later distribute).
- **Simulation is stateless per fixture.** Given a state matrix snapshot, the GPU engine is a pure function: `(team_state_A, team_state_B, context) → probability_distribution`. This makes backtesting trivial.

### 2.2 Runtime topology

```
┌─────────────── SLOW LOOP (scheduler: APScheduler / cron) ───────────────┐
│  ingest_worker.py  →  feature_builder.py  →  sim_runner.py (GPU)        │
│        │                    │                     │                     │
│        ▼                    ▼                     ▼                     │
│   raw_events           state_matrices        fair_odds table            │
└───────────────────────────── DuckDB ────────────────────────────────────┘
                                   ▲
┌─────────────── FAST LOOP (asyncio event loop, single process) ──────────┐
│  odds_stream.py ──> devig.py ──> ev_filter.py ──> kelly.py ──> router   │
│                                                        │                │
│                                          ┌─────────────┴────────────┐   │
│                                          ▼                          ▼   │
│                                   paper_ledger.py            betfair_api│
│                                   (default)                  (gated)    │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.3 Repository layout

```
footquant/
├── pyproject.toml              # uv or poetry; pin CUDA-matched CuPy build
├── config/
│   ├── settings.yaml           # API keys via env refs, mode: paper|live
│   └── risk.yaml               # kelly_fraction, stop_loss, liability caps
├── footquant/
│   ├── contracts/              # Pydantic v2 models — THE source of truth
│   │   ├── events.py           # RawMatchEvent, PlayerStat, Lineup
│   │   ├── state.py            # TeamStateMatrix, PlayerVector
│   │   ├── simulation.py       # SimRequest, SimResult, FairOdds
│   │   ├── market.py           # OddsTick, DeviggedMarket, EVSignal
│   │   └── execution.py        # Order, Fill, LedgerEntry, Settlement
│   ├── data_pipeline/          # Module 1
│   ├── features/               # Module 2
│   ├── sim_engine/             # Module 3 (CuPy kernels + CPU fallback)
│   ├── market_engine/          # Module 4
│   ├── execution/              # Module 5 (paper/ + live/)
│   └── analytics/              # calibration, PnL reports, CLV tracking
├── tests/                      # pytest; GPU tests marked @pytest.mark.gpu
├── notebooks/                  # exploration only, never imported
└── scripts/                    # run_ingest.py, run_sim.py, run_fastloop.py
```

---

## Part 3 — Dependencies & Environment

### 3.1 System prerequisites

| Layer | Requirement | Notes |
|---|---|---|
| OS | Linux (Ubuntu 22.04+) or Windows + WSL2 | CUDA on WSL2 works well for RTX 3060 |
| GPU driver | NVIDIA driver ≥ 535 | `nvidia-smi` must show the 3060 |
| CUDA Toolkit | 12.x | Match CuPy wheel: `cupy-cuda12x` |
| Python | 3.11+ | Pattern-matching + perf gains |
| Rust (optional, Phase 4) | stable toolchain | For the live execution hot path if needed |

### 3.2 Python dependencies

```toml
# pyproject.toml — core groups
[project.dependencies]
# Data & analytics
polars = ">=1.0"
duckdb = ">=1.0"
pyarrow = ">=16"
numpy = ">=1.26"
scipy = ">=1.13"          # Poisson baseline, Shin's method root-finding

# GPU
cupy-cuda12x = ">=13"      # or torch>=2.3 if you prefer PyTorch kernels

# Networking
httpx = ">=0.27"           # async REST ingestion
websockets = ">=12"        # exchange streams
tenacity = ">=8"           # retry/backoff on API workers

# Validation & config
pydantic = ">=2.7"
pydantic-settings = ">=2"

# Scheduling & ops
apscheduler = ">=3.10"
structlog = ">=24"         # structured JSON logs for every order/signal

[project.optional-dependencies]
live = ["betfairlightweight>=2.19", "flumine>=2.6"]
dev  = ["pytest", "pytest-asyncio", "hypothesis", "ruff", "mypy"]
```

Notes on choices:
- **Polars over pandas** everywhere in the feature layer — lazy frames make the state-matrix builds fast and memory-safe.
- **DuckDB over SQLite** — columnar OLAP, native Parquet/Arrow, and it can query Polars frames zero-copy. Use SQLite only if you need concurrent writers from many processes (DuckDB is single-writer).
- **CuPy first, custom CUDA C++ later.** CuPy's `RawKernel` lets you drop to hand-written CUDA only for the inner transition loop if profiling demands it. Don't start in C++.
- **flumine/NautilusTrader are optional.** Your custom ledger spec is simple enough that a bespoke ~500-line engine will be easier to reason about than bending a framework. Consider flumine only at Phase 4 for its Betfair stream handling.

---

## Part 4 — Module Build Guides

### Module 1 — Data Ingestion & Storage Pipeline

**Goal:** durable, idempotent, resumable ingestion of match/event/odds history into DuckDB.

**Build steps:**

1. **Define contracts first** (`contracts/events.py`): `RawMatchEvent` (match_id, minute, second, event_type, player_id, x, y, xg, outcome), `PlayerMatchStat`, `Lineup`, `RefereeProfile`. Every API response is parsed into these before storage — never store raw JSON blobs as your primary format (keep a raw archive table for reprocessing, though).

2. **Async worker pattern.** One `IngestWorker` class per data source, each an async generator yielding contract objects. Use `httpx.AsyncClient` with `tenacity` retry (exponential backoff, jitter), a token-bucket rate limiter per provider, and an `asyncio.Semaphore` to cap concurrency (most football APIs allow 10–60 req/min on free/cheap tiers).

3. **Idempotency via upsert keys.** DuckDB: `INSERT ... ON CONFLICT DO UPDATE` keyed on `(provider, match_id, event_seq)`. Store an `ingest_watermark` table (provider, last_cursor, updated_at) so restarts resume cleanly.

4. **Schema:** three layers of tables —
   - `raw_*` (verbatim archive, JSON column, partitioned by season)
   - `core_*` (validated contract rows)
   - `mart_*` (feature-ready aggregates written by Module 2)

5. **Data sources to evaluate:** football-data.org (free, basic), API-Football, StatsBomb open data (free historical event data — ideal for Phase 1/2 development before paying for live feeds), Understat-style xG scrapes, and FBref exports. Build the worker abstraction so a provider is a plugin.

**Acceptance criteria:** full EPL 2020–2025 seasons loaded; re-running the ingestor produces zero duplicate rows; a killed worker resumes from watermark.

---

### Module 2 — Feature & State-Matrix Engineering

**Goal:** convert `core_*` tables into the numeric tensors the GPU engine consumes.

**The state representation (the most important design decision in the project):**

Model each team as a small set of matrices over **pitch zones**. A practical starting grid is 3 zones (Def third, Mid, Att third) or 3×3 if you want lane structure. For each team, per-fixture snapshot:

- **Transition matrix T (Z×Z):** probability that a possession in zone *i* moves to zone *j* in the next "tick," estimated from event chains (pass/carry sequences).
- **Shot vector s (Z):** probability a possession in zone *i* ends in a shot this tick.
- **Conversion vector g (Z):** P(goal | shot from zone *i*) — anchored on xG per zone, shrunk toward league mean.
- **Turnover matrix / defensive pressure D (Z):** P(losing possession in zone *i*), a function of the *opponent's* defensive intensity in that zone.
- **Fatigue decay λ(t):** multiplicative decay on pressing/turnover parameters as a function of match minute, fitted per team from second-half vs first-half deltas.
- **Context modifiers:** home advantage multiplier, rest days, lineup-strength delta (sum of player vectors of confirmed XI vs. season-typical XI), referee card/foul tendency (affects turnover rates).

**Estimation approach:** empirical Bayes / shrinkage everywhere. Raw per-team zone counts are noisy over a season; shrink each team's parameters toward the league prior weighted by sample size (`posterior = (n·team + k·league) / (n + k)`, tune k ≈ 300–600 possessions). Use exponential time-decay weighting (half-life ~10 matches) so recent form dominates.

**Implementation:** pure Polars lazy pipelines reading `core_*`, writing `mart_state_matrices` as fixed-shape float32 arrays (store as DuckDB `FLOAT[]` or Parquet sidecar files keyed by team/date). Add a `StateMatrixBuilder.validate()` that asserts rows of T are simplexes (sum to 1 ± 1e-6) — this catches 90% of feature bugs before they reach the GPU.

**Acceptance criteria:** for any (team, as_of_date) you can materialize a `TeamStateMatrix` in <50ms; matrices are reproducible bit-for-bit from `core_*`.

---

### Module 3 — GPU Markov-Monte Carlo Simulation Engine

**Goal:** 100,000 full-match simulations per fixture in <1.5s on the RTX 3060.

**Simulation model (per thread = one match):**

A match is a sequence of discrete ticks (e.g., 1 tick ≈ 10 seconds → ~540 ticks). Match state per thread: possession owner (0/1), current zone, score A, score B, minute. Each tick:

1. Sample turnover: possession may flip based on `D_opponent[zone] · fatigue(t)`.
2. Sample shot: with prob `s[zone]`, a shot occurs; goal with prob `g[zone]`; on goal, reset to kickoff state.
3. Otherwise sample zone transition from row `T[zone]`.

**Branch-free vectorization (the core trick):** never write per-thread `if`. Represent all 100k matches as arrays and advance them in lockstep:

```python
# shapes: everything (N,) where N = 100_000; states are int8/float32
u = cp.random.random((N, 3), dtype=cp.float32)      # one RNG draw block per tick

turnover = (u[:, 0] < turnover_p[poss, zone]).astype(cp.int8)
poss     = poss ^ turnover                           # XOR flip, no branch
zone     = zone * (1 - turnover) + mirror_zone(zone) * turnover

shot     = (u[:, 1] < shot_p[poss, zone]) & (turnover == 0)
goal     = shot & (u[:, 2] < conv_p[poss, zone])
score_a += goal & (poss == 0)
score_b += goal & (poss == 1)

# zone transition via inverse-CDF sampling on precomputed cumulative T
zone     = cp.searchsorted(...)  # vectorized categorical sample
```

Every conditional becomes a boolean mask multiplied/added in — warps never diverge because all threads execute identical instructions.

**Performance engineering checklist:**
- Pre-generate RNG in blocks with `cp.random.Generator(Philox)` — one `(N, ticks, 3)` allocation is ~650MB at float32 for 540 ticks, which fits in 12GB VRAM; or generate per-tick to be safe.
- Precompute **cumulative** transition matrices on host once, upload once; all per-tick work is gathers + comparisons.
- Reduce on device: after the tick loop, compute `P(home)`, `P(draw)`, `P(away)`, full correct-score grid (e.g., 8×8 histogram via `cp.bincount(score_a*8+score_b)`), over/under lines, and BTTS — return only these scalars/small arrays to host.
- Keep a **NumPy CPU fallback** with identical code paths (CuPy and NumPy share API) — mandatory for CI and for validating GPU output (`cp.testing.assert_allclose` between backends at N=10k).
- Benchmark with `cp.cuda.Event` timing, not `time.time()` (async launches lie).

**Calibration (do not skip):** simulate every historical fixture as-of its date, compare simulated probabilities to outcomes with **Brier score and log-loss**, and against the closing market line. Your Phase 1 Poisson model is the benchmark to beat — if the Markov engine doesn't beat Poisson on log-loss, the extra state structure isn't earning its complexity yet.

**Acceptance criteria:** 100k sims <1.5s wall-clock (device-timed); CPU/GPU parity test passes; backtest log-loss ≤ Poisson baseline on a held-out season.

---

### Module 4 — Market Discrepancy & +EV Engine

**Goal:** turn live exchange prices + model fair odds into filtered, timestamped EV signals.

**Build steps:**

1. **Odds ingestion.** Async WebSocket client (Betfair Exchange Stream API or Smarkets) producing `OddsTick` objects (market_id, selection, back_price, lay_price, size_available, ts). Buffer into an in-memory book per market; persist ticks to DuckDB in batched writes (every 1–2s) for backtesting.

2. **De-vigging.**
   - *Multiplicative:* implied `q_i = 1/odds_i`; true `p_i = q_i / Σq_j`. Fast, adequate for liquid 1X2 markets.
   - *Shin's method:* models insider trading proportion `z`; solve for `z` such that Shin-adjusted probabilities sum to 1 (scipy `brentq` root-find). Better for markets with favourite-longshot bias. Implement both, log both, and compare which better predicts outcomes over your paper period.
   - On an *exchange*, also consider mid-price (back/lay midpoint) minus commission as a third "true price" estimate — exchange books are already near-vigless.

3. **EV computation & filter.** `EV = p_model × odds_available − 1`, evaluated against the *actual best available back price with size*, not last-traded. Flag `EV ≥ 0.03`. Additionally require: minimum liquidity (e.g., £50 at price), model confidence gate (enough simulation samples that Monte Carlo standard error < 0.5% for that probability), and **staleness check** — reject if the odds tick or the sim snapshot is older than a configurable threshold.

4. **Signal log.** Every evaluation (fired or not) is written with model prob, market prob, EV, timestamps. This log is what makes the 30-day paper trial scientifically useful — you'll compute **closing line value (CLV)**: did the market move toward your price by kickoff? Positive CLV is the single best early predictor that the model has genuine edge, long before PnL variance settles.

**Acceptance criteria:** end-to-end tick→signal latency <100ms in paper mode; both de-vig methods unit-tested against hand-computed cases; CLV report runnable from logs alone.

---

### Module 5 — Risk Sizing & Dual Execution Infrastructure

**Goal:** Kelly-governed sizing routed to either the custom paper ledger (default) or Betfair (gated).

**5a. Kelly sizing.** `f* = (p·b − q)/b` where `b = odds − 1`, `q = 1 − p`; stake = `bankroll × f* × kelly_fraction` (0.25–0.50 from `risk.yaml`). Clamp to per-bet liability cap and floor to minimum exchange stake (£2 on Betfair). Recompute bankroll from ledger before every bet — never cache it.

**5b. Custom paper-trading engine.** A small state machine over the ledger tables:

- Tables: `ledger_balance`, `orders` (id, market, selection, side, requested_price, requested_stake, status, ts), `fills` (order_id, matched_price, matched_stake, ts), `settlements` (order_id, result, gross, commission, net, ts).
- **Fill simulation:** on order placement, look at the recorded order book at `ts + latency_ms` (configurable artificial delay, e.g., 250ms). Fill up to `size_available` at requested price or better; partial fills allowed; unmatched remainder either lapses or rests (configurable).
- **Commission:** 2% (configurable) on *net market winnings*, applied at settlement, matching Betfair's model.
- **Settlement worker:** slow-loop job that reads ingested full-time results, resolves every open order (win/lose/void for abandoned fixtures), writes settlements, and updates balance atomically (single DuckDB transaction).
- **Invariant tests:** balance must always equal initial + Σ(net settlements) − Σ(open liabilities); property-test this with Hypothesis.

**5c. Live engine (Phase 4).** `betfairlightweight` for auth (cert-based login), market catalogue mapping (your fixture IDs ↔ Betfair market IDs — build this mapping table early, it's fiddly), and order placement. Hard guardrails, each enforced *independently* in code, not just config:
- Daily stop-loss: executor refuses new orders once realized+unrealized daily loss hits cap.
- Per-bet liability cap and per-market exposure cap.
- Rate limiter on API calls (Betfair enforces transaction limits — exceeding them costs money).
- Stale-odds rejection and a global kill-switch file/env-var checked before every placement.
- Mode flag: `mode: paper` is the default; `mode: live` requires an explicit second confirmation env var.

**Acceptance criteria:** ledger invariants hold under 10k randomized simulated orders; paper and live engines expose the identical `ExecutionEngine` interface so the fast loop doesn't know which it's talking to.

---

## Part 5 — Roadmap & Milestones

### Phase 1 — Data Foundation & Poisson Baseline (Weeks 1–3)
- Scaffold repo, contracts package, config, logging, CI (ruff + mypy + pytest).
- Build ingestion workers; load ≥5 seasons of EPL data (StatsBomb open data + one live-capable API).
- Implement Dixon-Coles-adjusted Poisson model (attack/defence strengths, home advantage, time decay) as the analytical baseline.
- **Milestone:** backtest report — Poisson log-loss/Brier on a held-out season, vs. market closing prices.

### Phase 2 — GPU Simulation Engine (Weeks 4–7)
- Zone-transition state matrices (Module 2) with shrinkage estimation.
- NumPy reference simulator → CuPy port → benchmark and optimize to <1.5s/100k.
- CPU/GPU parity tests; calibration backtest vs. Phase 1 baseline.
- **Milestone:** Markov-MC beats Poisson on held-out log-loss, at target throughput.

### Phase 3 — Odds, De-Vig & 30-Day Paper Trial (Weeks 8–13)
- WebSocket odds client + tick persistence; multiplicative + Shin de-vig; EV filter; signal log.
- Paper-trading ledger with fills, commission, latency, settlement; Kelly sizing.
- Run the full fast loop live-in-paper across a 30-day EPL window.
- **Milestone:** trial report — number of signals, average EV at placement, CLV distribution, simulated PnL and drawdown. Go/no-go gate: positive mean CLV is the key criterion (not raw PnL, which is noise at this sample size).

### Phase 4 — Live Integration & Guardrails (Weeks 14–16+)
- Betfair auth, market-ID mapping, order placement behind the shared interface.
- Independent guardrail enforcement + kill switch; shadow mode (live prices, paper fills) for 1–2 weeks.
- Transition to minimum-stake live testing only if Phase 3 gate passed.
- **Milestone:** 100 live minimum-stake bets with zero guardrail violations and full audit logs.

### Ongoing analytics track (all phases)
- `analytics/` package: weekly calibration plots (reliability diagrams), CLV tracking, feature drift monitoring, and bankroll variance simulation (Monte Carlo the *betting record itself* to understand expected drawdowns at 0.25K vs 0.50K — you will likely find 0.25K or lower is the sane choice).

---

## Part 6 — Key Risks & Honest Caveats

- **Edge is the hard part, not the engineering.** Exchange closing prices on EPL 1X2 markets are extremely efficient. A well-built system with no edge loses exactly the commission, efficiently. The CLV gate in Phase 3 exists to detect this cheaply before any capital is at risk.
- **Data quality dominates model sophistication.** Confirmed lineups ~1hr before kickoff move markets more than anything in your feature set; if your lineup feed is slower than the market's, that "edge" is negative.
- **Monte Carlo SE:** at N=100k, a 50% probability has SE ≈ 0.16% — fine. But rare events (e.g., 5-3 correct score) have huge relative error; don't bet exotic markets off raw simulation counts without smoothing.
- **Betfair API terms & licensing:** automated betting is permitted via the developer program, but check current app-key tiers, transaction charges, and (in the UK) that everything stays within your personal licensed-operator account terms.
- **DuckDB single-writer:** route all writes through one process per database file, or use separate files per domain (market ticks vs. core data) to avoid lock contention between loops.
