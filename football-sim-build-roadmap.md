# Quantitative Football Simulation & Value-Betting Advisory Tool
## Detailed Build Prompt, Architecture & Roadmap

---

## Part 1 — Master Build Prompt

Use this as the seed prompt for an AI coding agent (Claude Code, etc.) or as the opening brief for a developer. It condenses the full spec into an actionable instruction set.

> **PROMPT:**
>
> Build a modular Python 3.11+ quantitative football modelling system with six decoupled packages under a single monorepo (`footquant/`): `data_pipeline`, `features`, `sim_engine`, `market_engine`, `execution`, and `services`. The system ingests EPL match/event data asynchronously into DuckDB, transforms it into per-team/per-player state-vector matrices with Polars, runs 100,000 parallel Markov-chain Monte Carlo match simulations on an RTX 3060 using CuPy (target: <1.5s per fixture batch), polls odds from multiple UK bookmakers via a commercial odds API — not a single exchange feed — alongside a read-only Betfair exchange price used purely as a fair-value benchmark, de-vigs bookmaker prices (multiplicative + Shin's method), flags value bets against the best available bookmaker price, translates fractional Kelly into a suggested stake in pounds, and surfaces everything through a Streamlit app where the user manually places any bet themselves and logs it afterwards for tracking and settlement.
>
> The app never places a bet, never holds betting-account credentials, and never touches anyone's money. It is an advisory and record-keeping tool, not an execution system.
>
> Constraints:
> - All inter-module contracts defined as Pydantic v2 models; no module imports another's internals — only its public schema + interface.
> - GPU kernels must be branch-free (vectorized masks instead of if/else); team state matrices stay resident in VRAM; only scalar reductions cross the PCIe bus.
> - Every simulated probability, identified edge, stake suggestion, and settlement is logged to DuckDB with timestamps for later calibration analysis (Brier score, log-loss, closing-line-value).
> - There is no automated execution path anywhere in the system, live or paper. Betting decisions and bet placement stay entirely with the human user; the app's job stops at a clear, honestly-uncertain suggestion.
> - Deliver in phases: (1) async ingestor + Poisson baseline, (2) GPU Markov-MC engine benchmarked at 100k runs + the app's service layer, (3) multi-bookmaker odds aggregation + de-vig + manual bet tracking + a 30-day validation trial + the core app screens, (4) rollout hardening — notifications, wider bookmaker/league coverage, deployment, friends onboarding.
>
> Start with Phase 1. Scaffold the repo, write the Pydantic contracts for all six modules first, then implement the ingestor.

---

## Part 2 — System Architecture

### 2.1 Design philosophy

The system is an **event-driven pipeline with a pull-based analytical core and a human in the loop at the only step that touches money**. Data flows one direction (ingest → features → simulate → compare → advise), but each module is independently runnable and testable via its DuckDB-backed contract tables. This means:

- **Contracts over calls.** Modules communicate through typed schemas (Pydantic models mirrored as DuckDB tables), not direct function imports. You can replay any stage from stored data.
- **Two clocks, not three.** A *slow loop* (hourly/daily: data ingestion, feature refresh, pre-match simulation) and a *value loop* (polling every 30–60 seconds: multi-bookmaker odds, de-vig, EV filtering, stake guidance, notification). Keep them in separate processes; they meet only at the DuckDB store and an in-memory pub/sub queue. There is deliberately no third, order-placing clock — execution happens on the human's own timescale, at their own bookmaker, outside the system entirely.
- **Simulation is stateless per fixture.** Given a state matrix snapshot, the GPU engine is a pure function: `(team_state_A, team_state_B, context) → probability_distribution`. This makes backtesting trivial.

### 2.2 Runtime topology

```
┌─────────────── SLOW LOOP (scheduler: APScheduler / cron) ───────────────┐
│  ingest_worker.py  →  feature_builder.py  →  sim_runner.py (GPU)        │
│        │                    │                     │                     │
│        ▼                    ▼                     ▼                     │
│   raw_events           state_matrices        fair_odds table            │
└───────────────────────────── core.duckdb ────────────────────────────────┘
                                   ▲
┌─────────────── VALUE LOOP (asyncio, polling every 30–60s) ──────────────┐
│  odds_poll.py ──> devig.py ──> ev_filter.py ──> stake_guidance.py       │
│  (bookmakers +                                        │                │
│   Betfair ref. price, read-only)                      ▼                │
│                                          signal_log + notifier          │
└───────────────────────────── market.duckdb ──────────────────────────────┘
                                   │
                                   ▼   (human reads a notification, bets manually elsewhere)
┌─────────────── APP (Streamlit; calls footquant/services/ only) ─────────┐
│  renders fixtures / signals / performance from the services layer      │
│  manual bet log/edit  →  LoggedBet  →  settlement worker (slow loop)   │
└───────────────────────────────────────────────────────────────────────────┘
```

### 2.3 Repository layout

```
footquant/
├── pyproject.toml              # uv or poetry; pin CUDA-matched CuPy build
├── config/
│   ├── settings.yaml           # API keys via env refs, odds-provider config
│   └── risk.yaml               # kelly_fraction, personal stake/loss limits
├── footquant/
│   ├── contracts/              # Pydantic v2 models — THE source of truth
│   │   ├── events.py           # RawMatchEvent, PlayerMatchStat, Lineup, RefereeProfile
│   │   ├── state.py            # TeamStateMatrix, PlayerVector
│   │   ├── simulation.py       # SimRequest, SimResult, FairOdds
│   │   ├── market.py           # OddsTick, DeviggedMarket, EVSignal
│   │   └── execution.py        # LoggedBet, SimulatedSignalResult, Settlement
│   ├── data_pipeline/          # Module 1
│   ├── features/                # Module 2
│   ├── sim_engine/               # Module 3 (CuPy kernels + CPU fallback)
│   ├── market_engine/             # Module 4 — odds aggregation & edge detection
│   ├── execution/                  # Module 5 — validation & bet tracking (no order placement)
│   ├── services/                    # Module 6 — read/command services the app calls; no UI logic here
│   └── analytics/                    # calibration, CLV tracking, drift monitoring
├── app/                         # Module 6 — Streamlit screens; call services/, never the DB directly
├── tests/                       # pytest; GPU tests marked @pytest.mark.gpu
├── notebooks/                   # exploration only, never imported
└── scripts/                     # run_ingest.py, run_sim.py, run_valueloop.py
```

> **Note on current implementation status.** `contracts/execution.py` is already implemented (task `P0-13`) with an automated-execution shape — `Order`, `Fill`, `LedgerEntry`, `Settlement`, where `Fill.matched_price`/`matched_stake` and the commission math assume an order book to match against. That shape was written before this pivot and no longer fits: there is no order book here, and a bookmaker price is either taken or it isn't — there's no partial fill to model. It should become something closer to `LoggedBet` (bookmaker, selection, price_taken, stake, placed_at) and a `SimulatedSignalResult` (what a signal would have returned at the best price when it fired, with no execution semantics at all) before Module 5 work (`P3-13`–`P3-19`) starts. Flagged here rather than changed silently, since it means revisiting already-committed, tested code.

---

## Part 3 — Dependencies & Environment

### 3.1 System prerequisites

| Layer | Requirement | Notes |
|---|---|---|
| OS | Linux (Ubuntu 22.04+) or Windows + WSL2 | CUDA on WSL2 works well for RTX 3060 |
| GPU driver | NVIDIA driver ≥ 535 | `nvidia-smi` must show the 3060 |
| CUDA Toolkit | 12.x | Match CuPy wheel: `cupy-cuda12x` |
| Python | 3.11+ | Pattern-matching + perf gains |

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
httpx = ">=0.27"           # async REST ingestion + odds-provider polling — no streaming needed
tenacity = ">=8"           # retry/backoff on API workers

# Validation & config
pydantic = ">=2.7"
pydantic-settings = ">=2"

# Scheduling & ops
apscheduler = ">=3.10"
structlog = ">=24"         # structured JSON logs for every signal and logged bet

# App
streamlit = ">=1.35"       # Module 6 screens

[project.optional-dependencies]
betfair-ref = ["betfairlightweight>=2.19"]   # READ-ONLY exchange reference price for CLV only
notify      = ["python-telegram-bot>=21"]     # or your chosen push/email provider — Phase 4
dev         = ["pytest", "pytest-asyncio", "hypothesis", "ruff", "mypy"]
```

Notes on choices:
- **Polars over pandas** everywhere in the feature layer — lazy frames make the state-matrix builds fast and memory-safe.
- **DuckDB over SQLite** — columnar OLAP, native Parquet/Arrow, and it can query Polars frames zero-copy. Use SQLite only if you need concurrent writers from many processes (DuckDB is single-writer).
- **CuPy first, custom CUDA C++ later.** CuPy's `RawKernel` lets you drop to hand-written CUDA only for the inner transition loop if profiling demands it. Don't start in C++.
- **No order-management framework, on purpose.** There's no automated execution to manage — `flumine`, NautilusTrader, and similar solve a problem this project no longer has. `betfairlightweight` earns its place only for its read-only market-data client, pulling an exchange reference price for closing-line-value analysis; nothing in the codebase should ever call its order-placement endpoints.
- **Polling, not streaming, for odds.** A 30–60s cadence against a commercial odds API is more than enough once nothing downstream executes automatically — this is what drops `websockets` from the dependency list entirely.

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

### Module 4 — Odds Aggregation & Edge Detection

**Goal:** turn multi-bookmaker prices and the model's fair odds into filtered, timestamped value-bet signals, priced against what a user can actually take at their own bookmaker — not an exchange most of them don't hold an account on.

**Build steps:**

1. **Choose a provider.** Evaluate a commercial odds API (The Odds API, OddsJam, or similar) on UK bookmaker coverage (Ladbrokes, Unibet, bet365, and whatever else your users actually hold accounts with), update frequency, cost, and — critically — whether its licence permits showing derived signals to other people at all (see Part 6). Document the choice and its terms in `docs/adr/`.

2. **Odds ingestion.** A polling client — not a stream, since nothing downstream executes automatically — on a 30–60s cadence, budgeted against the provider's request quota. Persist every observed price per bookmaker with timestamps to `market.duckdb`, so line movement and closing prices are reconstructable later.

3. **Normalisation & mapping.** Map each provider's bookmaker names and market types onto internal identifiers (the same market from three books needs to land in one comparable row), and maintain a fixture-to-provider-event mapping with fuzzy team-name resolution plus a manual override table for the inevitable mismatches.

4. **Betfair as reference only.** Pull Betfair exchange prices purely as a read-only fair-value benchmark for closing-line-value analysis — never as a price to bet against, and never behind an order-placement call. Exchange prices are the best available estimate of true probability precisely because nobody there is paying a bookmaker's margin.

5. **De-vigging.**
   - *Multiplicative:* implied `q_i = 1/odds_i`; true `p_i = q_i / Σq_j`. Fast, adequate for liquid 1X2 markets.
   - *Shin's method:* models insider trading proportion `z`; solve for `z` such that Shin-adjusted probabilities sum to 1 (scipy `brentq` root-find). Better for markets with favourite-longshot bias. Implement both, log both, and compare which better predicts outcomes.

6. **Best-price selection & EV.** For each market, find the best price across all covered bookmakers and record which book offers it. `EV = p_model × best_bookmaker_price − 1`, recomputed on every odds refresh — always against a price the user could actually take, never the exchange price.

7. **Signal filters.** A minimum edge threshold, a model-confidence gate on Monte Carlo standard error, and a staleness rejection for prices older than the refresh window. Each filter independently toggleable and unit-tested.

8. **Signal log.** Every evaluation (flagged or not) is written with model probability, every bookmaker's price, the derived edge, and all timestamps — this is what the validation trial and CLV analysis run from.

**Acceptance criteria:** a full gameweek maps to bookmaker odds with zero unresolved fixtures; both de-vig methods unit-tested against hand-computed cases; a full match day of polling stays inside the provider's quota; a CLV report is runnable from the signal log alone.

---

### Module 5 — Validation & Bet Tracking

**Goal:** turn a value signal into an honest, trackable record — what it suggests, what actually happened — with no money ever moving through the system itself.

**Build steps:**

**5a. Stake guidance.** `f* = (p·b − q)/b` where `b = odds − 1`, `q = 1 − p`; suggested stake = `bankroll × f* × kelly_fraction` (0.25–0.50 from `risk.yaml`), clamped to the user's own stated limits and always shown in pounds, never as a bare fraction. This is guidance only — nothing in the system places it.

**5b. Simulated track record.** For every signal that fires, record what it would have returned at the best price available at that moment. No execution model is needed here — no fills, no partial matches, no commission — a bookmaker price is a price you either get or don't, not a resting order in a book. This is how the model earns trust before anyone risks real money on it, and it runs automatically and indefinitely, independent of whether any user ever logs a real bet.

**5c. Manual bet logging.** The user records what they actually did: bookmaker, selection, price taken, stake, timestamp. The price taken is what settles, not the price the signal suggested — bookmaker prices move and vary by book, so a logged bet is allowed to diverge from the signal it came from and still settle correctly.

**5d. Settlement.** A slow-loop job reads ingested full-time results and settles both simulated signals and user-logged bets — win/lose/void for abandoned fixtures — in one atomic transaction per record, so no partially-settled state is ever reachable. Each user's ledger is fully separate: no shared funds, no pooled positions, one user's record invisible to another.

**5e. Closing line value.** For every signal and every logged bet, compare the price taken (or the price at signal time, for simulated ones) against the closing Betfair reference price. This — not simulated PnL — is what a decision to widen the rollout should rest on: PnL is noise at the sample sizes a 30-day trial produces, while positive mean CLV is an earlier and more reliable signal of genuine edge.

**Acceptance criteria:** ledger invariants (`balance = starting bankroll + settled returns − staked amounts`) hold under 10k randomised, property-tested orderings; a logged bet can differ from its originating signal and still settle correctly; the 30-day validation trial produces a go/no-go report driven by CLV, not by simulated profit.

> See the note at the end of §2.3 — `contracts/execution.py` currently models an automated order book (`Order`/`Fill`) that predates this design and needs reworking into `LoggedBet`/`SimulatedSignalResult` before this module starts.

---

### Module 6 — App & Interface

**Goal:** make the model's output usable by someone who has never seen a probability distribution, without ever letting the app itself place or hold a bet. Build the service layer during Phase 2, so it has something real to talk to; build the screens alongside Phase 3, so the validation trial is monitored through the app rather than through logs.

**Build steps:**

1. **Service layer first.** `footquant/services/` holds every read and command the UI needs — upcoming fixtures, predictions, current value signals with their bookmaker, a user's logged bets, performance summaries — plus commands to log/edit/delete a bet and adjust settings. There is no place-bet command anywhere in this layer; the app never touches a betting account. No UI file may query the database or call a model directly — this is what lets a future React frontend reuse the same package unchanged.

2. **Plain-language translation.** One central module turns every number into a sentence before it reaches a screen: a probability into "about 6 times in 10," an edge into "Unibet is offering roughly 4% better than we think it should be," a risk setting into "Cautious / Balanced / Aggressive." No raw probability, odds ratio, or statistical term should appear anywhere in the UI — enforce this with a unit test over the translation module's vocabulary, not by convention.

3. **Core screens (Streamlit).** Home (status + today's flagged bets), Matches (predictions as words plus a probability bar, not a table of decimals), Match detail (an uncertainty range more prominent than the point estimate, plus every bookmaker's current price), Value Bets (bookmaker, price, suggested stake in pounds, plain reason — actionable from a phone in under a minute, with a deep link to the bookmaker where the provider supplies one), My Bets (a fast bet-logging form — three taps or fewer — plus history), Performance (accuracy and CLV explained in words), Settings (bankroll, a risk slider showing the resulting stake, personal limits, alert preferences).

4. **Safety and comprehension are not an afterthought.** The app is advice-only and says so where the advice appears, not buried in a terms page. Every projection renders as a range, never a bare number. Low-confidence signals look visually distinct from strong ones. Personal stake/loss limits, session-length reminders, a cooling-off period, and a self-exclusion switch are enforced in the service layer, not just hidden behind a UI toggle. Onboarding states plainly that the model may have no edge at all and links to GamCare and the National Gambling Helpline. Users are told upfront — not after the fact — that bookmakers routinely restrict or close the accounts of consistently winning customers, since that materially affects how useful the tool is to them long-term.

**Acceptance criteria:** no database query or model call exists outside `footquant/services/`; the translation module's wording is unit-tested; a bet can be logged in three taps or fewer; every screen is usable one-handed on a phone.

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
- Build the Module 6 service layer (`M6-01`–`M6-05`) in parallel, so the app has something real to talk to once Phase 3 produces signals.
- **Milestone:** Markov-MC beats Poisson on held-out log-loss, at target throughput.

### Phase 3 — Odds Aggregation, De-Vig & Validation Trial (Weeks 8–13)
- Multi-bookmaker odds polling, provider normalisation, and a read-only Betfair reference price; multiplicative + Shin de-vig; best-price EV filter against what a user can actually take; signal log.
- Stake guidance (pounds, not a fraction), a simulated track record engine, manual bet logging, per-user ledger, automatic settlement.
- Build the core app screens (`M6-06`–`M6-14`) and the safety/comprehension layer (`M6-15`–`M6-22`) alongside this phase, so the trial is monitored through the app rather than through logs.
- Run the full value loop across a 30-day EPL window, recording simulated results only — no real money from anyone.
- **Milestone:** trial report — signal count, average edge at flagging, CLV distribution, simulated returns and drawdown. Go/no-go gate: positive mean CLV, not simulated profit, is the criterion for sharing the app with anyone.

### Phase 4 — Rollout & Hardening (Weeks 14+)
- Notification delivery (push, email, or Telegram) with per-user alert preferences and quiet hours, since a tool that only helps when someone is actively looking at it will mostly not help.
- Bookmaker and league coverage expansion, driven by what your actual users hold accounts on and want covered.
- Deployment somewhere your friends can reach it, with automated backups and uptime monitoring.
- Friends rollout: onboard users one at a time, watch how they use it, collect feedback in a structured way.
- **Milestone:** three users have completed a full week on the app and been debriefed, with no unhandled outages.

### Ongoing analytics track (all phases)
- `analytics/` package: weekly calibration plots (reliability diagrams), CLV tracking, feature drift monitoring, and bankroll variance simulation — simulate the betting record itself to understand realistic drawdowns at different risk settings, so the Settings screen's risk slider labels mean something real rather than being a guess.

---

## Part 6 — Key Risks & Honest Caveats

- **Edge is the hard part, not the engineering.** Exchange closing prices on EPL 1X2 markets are extremely efficient, and bookmaker prices are built on top of that efficiency plus their own margin. A well-built system with no genuine edge just produces signals that don't beat the bookmaker's margin over time — you find this out from CLV, not from anyone's bank balance, and finding it out early and cheaply, before the app is shared with anyone, is the entire point of the Phase 3 gate.
- **Data quality dominates model sophistication.** Confirmed lineups ~1hr before kickoff move prices more than anything in your feature set; if your lineup feed is slower than the bookmakers', any "edge" you're flagging is already gone by the time a user could act on it.
- **Monte Carlo SE:** at N=100k, a 50% probability has SE ≈ 0.16% — fine. But rare events (e.g., 5-3 correct score) have huge relative error; don't flag exotic markets off raw simulation counts without smoothing, and say so honestly in the confidence indicator rather than hiding it.
- **Bookmaker account restrictions.** Bookmakers routinely limit stakes or close the accounts of customers who consistently win — this is standard, well-known industry practice, not a hypothetical edge case. It's a real limit on how useful this tool can be to any one user over time, and users should be told this plainly before they start (`M6-20`), not discover it after their account gets restricted.
- **Odds data licensing & redistribution.** Commercial odds APIs commonly restrict redistributing derived data or signals to third parties — confirm this explicitly before showing anything to friends (`OPS-07`), and don't scrape bookmaker sites directly as a substitute, since that almost always breaches their terms outright.
- **Regulatory position.** Sharing an information-only tool with friends is a different thing from operating a betting product, but the line isn't always obvious — particularly the moment money changes hands for access, or the user base grows past people you know personally. Get this checked (`OPS-08`) before any wider rollout, and revisit it if the shape of the project changes.
- **DuckDB single-writer:** route all writes through one process per database file, or use separate files per domain (market ticks vs. core data) to avoid lock contention between loops.
