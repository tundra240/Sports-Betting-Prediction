# Quantitative Football Simulation & Value-Betting Advisory Tool
## Detailed Build Prompt, Architecture & Roadmap

---

## Part 1 — Master Build Prompt

Use this as the seed prompt for an AI coding agent (Claude Code, etc.) or as the opening brief for a developer. It condenses the full spec into an actionable instruction set.

> **PROMPT:**
>
> Build a modular Python 3.11+ quantitative football modelling system with six decoupled packages under a single monorepo (`footquant/`): `data_pipeline`, `features`, `sim_engine`, `market_engine`, `execution`, and `services`. Start entirely offline: archive historical EPL-and-below match CSVs (football-data.co.uk) into DuckDB, fit a Dixon-Coles-adjusted Poisson baseline, then a richer shot-based Monte Carlo model (shots generated → shots on target → goals, run on NumPy/CPU first — free CSV data has no event coordinates, so the original zone-transition design isn't buildable yet, and a GPU port only happens later if a CPU throughput benchmark actually shows it's needed), and benchmark both against the de-vigged bookmaker closing prices already present in the CSVs. Only once a model demonstrably beats the market on held-out data does the project spend any money or build any live infrastructure: polling odds from multiple UK bookmakers via a commercial odds API — not a single exchange feed — alongside a read-only Betfair exchange price used purely as a fair-value benchmark, de-vigging bookmaker prices (multiplicative + Shin's method), flagging value bets against the best available bookmaker price, translating fractional Kelly into a suggested stake in pounds, and surfacing everything through a Streamlit app where the user manually places any bet themselves and logs it afterwards for tracking and settlement.
>
> The app never places a bet, never holds betting-account credentials, and never touches anyone's money. It is an advisory and record-keeping tool, not an execution system.
>
> Constraints:
> - All inter-module contracts defined as Pydantic v2 models; no module imports another's internals — only its public schema + interface.
> - Nothing in Phase 1 or Phase 2 touches a network API or costs money — everything runs on downloaded CSVs, and the decision to proceed past either phase rests on an explicit, honestly-reported gate (does the model beat closing odds?), not on sunk effort.
> - If a GPU port ever happens, kernels must be branch-free (vectorized masks instead of if/else); state stays resident in VRAM; only scalar reductions cross the PCIe bus. This is deferred infrastructure, not a Phase 2 requirement — a shot-based model has a small enough state space that CPU may simply be fast enough.
> - Every simulated probability, identified edge, stake suggestion, and settlement is logged to DuckDB with timestamps for later calibration analysis (Brier score, log-loss, closing-line-value).
> - There is no automated execution path anywhere in the system, live or paper. Betting decisions and bet placement stay entirely with the human user; the app's job stops at a clear, honestly-uncertain suggestion.
> - Deliver in phases: (1) offline CSV archive + Poisson baseline, benchmarked against closing odds; (2) a shot-based Monte Carlo model + the app's service layer, gated on beating Phase 1's baseline; (3) — only if Phase 2's gate passes — live multi-bookmaker odds aggregation + de-vig + manual bet tracking + a 30-day validation trial + the core app screens; (4) rollout hardening — notifications, wider bookmaker/league coverage, deployment, friends onboarding, and reintroducing live match/event ingestion if it earns its place by then.
>
> Start with Phase 1. Scaffold the repo, write the Pydantic contracts for all six modules first, then build the offline CSV archive.

---

## Part 2 — System Architecture

### 2.1 Design philosophy

The system is an **event-driven pipeline with a pull-based analytical core and a human in the loop at the only step that touches money**. Data flows one direction (ingest → features → simulate → compare → advise), but each module is independently runnable and testable via its DuckDB-backed contract tables. This means:

- **Contracts over calls.** Modules communicate through typed schemas (Pydantic models mirrored as DuckDB tables), not direct function imports. You can replay any stage from stored data.
- **Two clocks, not three.** A *slow loop* (hourly/daily: data ingestion, feature refresh, pre-match simulation) and a *value loop* (polling every 30–60 seconds: multi-bookmaker odds, de-vig, EV filtering, stake guidance, notification). Keep them in separate processes; they meet only at the DuckDB store and an in-memory pub/sub queue. There is deliberately no third, order-placing clock — execution happens on the human's own timescale, at their own bookmaker, outside the system entirely. The value loop doesn't exist at all until Phase 3 — Phase 1 and 2 are offline batch jobs against a static CSV archive.
- **Simulation is stateless per fixture.** Given a state snapshot, the simulation engine is a pure function: `(team_state_A, team_state_B, context) → probability_distribution`. This makes backtesting trivial, and is exactly what makes the engine swappable — Poisson now, shot-based Monte Carlo next, GPU-ported later or never, all behind the same `SimRequest → SimResult` contract.

### 2.2 Runtime topology

```
┌─────────────── SLOW LOOP (scheduler: APScheduler / cron) ───────────────┐
│  ingest_worker.py  →  feature_builder.py  →  sim_runner.py (CPU;        │
│        │                    │                  GPU only if warranted)   │
│        ▼                    ▼                     ▼                     │
│   raw_events           state_matrices        fair_odds table            │
└───────────────────────────── core.duckdb ────────────────────────────────┘
                                   ▲
┌── VALUE LOOP (asyncio, polling every 30–60s) — Phase 3 onward only ─────┐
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

In Phase 1 and 2, `ingest_worker.py` is a one-off CSV archival script, not a scheduled job — there's no live source to poll yet, so "slow loop" just means "batch job you rerun by hand when new seasons are archived."

### 2.3 Repository layout

```
footquant/
├── pyproject.toml              # uv or poetry; CuPy build is an optional extra, not core
├── config/
│   ├── settings.yaml           # API keys via env refs, odds-provider config
│   └── risk.yaml               # kelly_fraction, personal stake/loss limits
├── footquant/
│   ├── contracts/              # Pydantic v2 models — THE source of truth
│   │   ├── events.py           # RawMatchEvent, PlayerMatchStat, Lineup, RefereeProfile
│   │   ├── state.py            # TeamStateMatrix (shot-generation profile), PlayerVector
│   │   ├── simulation.py       # SimRequest, SimResult, FairOdds
│   │   ├── market.py           # OddsTick, DeviggedMarket, EVSignal
│   │   └── execution.py        # LoggedBet, SimulatedSignalResult, Settlement
│   ├── data_pipeline/          # Module 1 — offline CSV archive now, live ingestion deferred
│   ├── features/                # Module 2 — shot-based feature engineering
│   ├── sim_engine/               # Module 3 — NumPy Monte Carlo; CuPy port only if benchmarked as needed
│   ├── market_engine/             # Module 4 — odds aggregation & edge detection (Phase 3+)
│   ├── execution/                  # Module 5 — validation & bet tracking (Phase 3+, no order placement)
│   ├── services/                    # Module 6 — read/command services the app calls; no UI logic here
│   └── analytics/                    # calibration, CLV tracking, drift monitoring
├── app/                         # Module 6 — Streamlit screens; call services/, never the DB directly
├── data/                        # downloaded CSV archive (Phase 1) — gitignored, rebuildable by one script
├── tests/                       # pytest; GPU tests marked @pytest.mark.gpu (none exist until a GPU port happens)
├── notebooks/                   # exploration only, never imported
└── scripts/                     # archive_csvs.py, run_sim.py, run_valueloop.py (Phase 3+)
```

---

## Part 3 — Dependencies & Environment

### 3.1 System prerequisites

| Layer | Requirement | Notes |
|---|---|---|
| OS | Linux, macOS, or Windows | Phase 1/2 are pure CPU/DuckDB — nothing platform-specific |
| Python | 3.11+ | Pattern-matching + perf gains |
| GPU driver | NVIDIA driver ≥ 535 | **Only if/when a CuPy port happens** — see Module 3. Not needed for Phase 1 or 2. |
| CUDA Toolkit | 12.x | Same — deferred until a CPU throughput benchmark justifies it |

### 3.2 Python dependencies

```toml
# pyproject.toml — core groups
[project.dependencies]
# Data & analytics
polars = ">=1.0"
duckdb = ">=1.0"           # also reads CSV directly — no separate CSV parsing library needed
pyarrow = ">=16"
numpy = ">=1.26"
scipy = ">=1.13"          # Poisson baseline, Shin's method root-finding

# Networking
httpx = ">=0.27"           # CSV archive downloads (Phase 1) + odds-provider polling (Phase 3+)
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
gpu         = ["cupy-cuda12x[ctk]>=13"]       # Phase 2, only if CPU throughput is a real constraint
betfair-ref = ["betfairlightweight>=2.19"]    # READ-ONLY exchange reference price for CLV — Phase 3+
notify      = ["python-telegram-bot>=21"]     # or your chosen push/email provider — Phase 4
dev         = ["pytest", "pytest-asyncio", "hypothesis", "ruff", "mypy"]
```

Notes on choices:
- **Polars over pandas** everywhere in the feature layer — lazy frames make the state-matrix builds fast and memory-safe.
- **DuckDB over SQLite** — columnar OLAP, native Parquet/Arrow, and it can read CSVs and query Polars frames zero-copy. Use SQLite only if you need concurrent writers from many processes (DuckDB is single-writer).
- **GPU is an extra, not a default.** Whether a GPU port is worth building at all is now an open question the roadmap deliberately defers to evidence (`P2-09`/`P2-10`): a shot-based model has a far smaller state space than the original zone-transition design, and may just run fast enough on NumPy. Don't pre-optimize for hardware the model might not need.
- **No order-management framework, on purpose.** There's no automated execution to manage — `flumine`, NautilusTrader, and similar solve a problem this project doesn't have. `betfairlightweight` earns its place only for its read-only market-data client, pulling an exchange reference price for closing-line-value analysis, and only from Phase 3 onward; nothing in the codebase should ever call its order-placement endpoints.
- **Polling, not streaming, for odds.** A 30–60s cadence against a commercial odds API is more than enough once nothing downstream executes automatically — this is what drops `websockets` from the dependency list entirely.

---

## Part 4 — Module Build Guides

### Module 1 — Offline Data Assembly (now) / Live Ingestion (deferred)

**Goal, Phase 1:** a reproducible, licence-clean archive of historical match data with zero network dependency once built, good enough to tell you whether a model can beat the market before you spend anything.

**Build steps:**

1. **Define contracts first** (`contracts/events.py`): `RawMatchEvent`, `PlayerMatchStat`, `Lineup`, `RefereeProfile`. These already exist (`P0-09`) and are source-agnostic — they don't care whether a row came from a CSV or a live API.

2. **Archive football-data.co.uk CSVs.** A fetch script pulling divisions E0–E4 (Premier League down to Conference) across every available season, saved to a local `data/` directory with checksums so the archive is rebuildable from scratch by one command — no manual downloading, ever.

3. **Load into DuckDB.** A typed schema, one row per match, with `division` and `season` as first-class columns (DuckDB's `read_csv` handles the parsing directly — no pandas needed).

4. **Column availability audit.** Older seasons don't carry shots, shots on target, corners, cards, referee, or closing-odds columns — map exactly what's usable for which period before building anything that assumes a column exists everywhere.

5. **Club name canonicalisation.** Team names vary across sources and seasons; build a mapping to canonical club IDs (openfootball's public-domain naming is a reasonable reference), with a manual override table, and handle promotion/relegation between divisions explicitly — a club needs to be trackable continuously across decades and divisions.

6. **Optional: Fjelstul historical depth.** The Fjelstul English Football Database extends coverage back to 1888 and is useful for long-run team-strength priors — but it's CC BY-SA 4.0 (share-alike), which has real implications if this project is ever shared or its outputs redistributed. Decide explicitly whether to integrate it, and record the reasoning either way.

7. **Data quality report.** Nulls, impossible values, duplicate fixtures, wrong match counts per season, season-boundary errors — every anomaly fixed or explicitly documented as known.

**Acceptance criteria:** the archive rebuilds from scratch with one command; every CSV loads without type-coercion warnings; a coverage table shows exactly what's usable for which era; every data-quality anomaly is accounted for.

**Deferred — live ingestion, for when live/current stats are added back:** the original design here was an async worker pattern — one `IngestWorker` class per data source (StatsBomb open data, football-data.org, API-Football), each an async generator over `httpx.AsyncClient` with `tenacity` retry and a token-bucket rate limiter, upserting into `raw_*`/`core_*` tables keyed on `(provider, match_id, event_seq)`, with an `ingest_watermark` table so a killed worker resumes cleanly instead of re-fetching from scratch. That design is sound and the watermark table already exists (`P0-07`) — it's simply not needed until this project has something live to poll, which is explicitly a later phase, not this one.

---

### Module 2 — Shot-Based Feature Engineering

**Goal:** convert the offline CSV archive into the per-team numeric features the Phase 2 simulator consumes — without event coordinates, so no pitch-zone transition matrix is buildable here (that was the original design; see the note in Module 3).

**The state representation:**

Free CSV data gives you match-level shots, shots on target, corners and cards — not event sequences — so the state per team is a small set of rates and ratios, not a matrix:

- **Shot generation rates:** shots created and shots conceded per match, time-decayed and shrunk toward the division mean by sample size (small-sample teams regress hard toward the average; a team with 3 matches of data shouldn't look wildly different from the division).
- **Shot quality proxy:** without xG, estimate quality from the shots-on-target ratio and the conversion rate (goals per shot on target) — shrunk heavily, since conversion in particular is extremely noisy at the sample sizes a single season gives you.
- **Contextual modifiers:** home advantage, rest days, and referee tendencies where the data supports them — each independently switchable via config, so a feature that turns out to add nothing can be turned off without a code change.

**Estimation approach:** the same empirical-Bayes shrinkage and exponential time-decay principle as the original design (`posterior = (n·team + k·league) / (n + k)`, half-life ~10 matches) — the *math* here didn't change with the pivot, only the *shape* of what's being estimated (rates and ratios rather than a zone-indexed matrix).

**Feature ablation.** Because this model has so few features compared to the original zone-transition design, it's practical (and important) to measure what each one actually contributes to out-of-sample accuracy — remove anything that survives on intuition alone rather than evidence.

**Acceptance criteria:** out-of-sample shot predictions beat a naive league-average model; implied goals reconcile with actual goals per team per season; every contextual feature can be ablated independently; features that add nothing are identified and removed.

---

### Module 3 — Shot-Based Monte Carlo Simulation Engine

**Goal:** simulate a match's score distribution from the Module 2 shot profile, on CPU first — decide whether a GPU port is worth building from a measured benchmark, not an assumption.

**Simulation model:** each iteration draws a number of shots for each team (from their shot-generation rate, adjusted for the opponent's shots-conceded rate and home advantage), converts a fraction of those to shots on target (the shot-on-target ratio), and converts a fraction of *those* to goals (the conversion rate). Run enough iterations (start at 100,000) to get a stable score distribution, then derive every market from it.

**Build steps:**

1. **NumPy reference simulator.** Readable, correct, vectorised across iterations (not a per-iteration Python loop) — this *is* the implementation until benchmarking says otherwise, not a placeholder for one.
2. **Analytic correctness tests.** Degenerate inputs with closed-form answers (zero shot rate, certain conversion, identical teams) to pin the simulator's behaviour before trusting it on real fixtures.
3. **Derive every market** — 1X2, over/under lines, both-teams-to-score, and the full correct-score grid — from the simulated distribution, and check they're mutually consistent (e.g. the correct-score grid sums to the same home-win probability as the direct 1X2 calculation).
4. **Standard error reporting.** Attach a Monte Carlo standard error to every probability (`SimResult` already carries this — `P0-11`) and flag any market too noisy to act on, notably exotic correct scores at realistic iteration counts.
5. **CPU throughput benchmark.** Measure how long 100,000 iterations of *this* model actually take — it has a far smaller state space than the original zone-transition design (no per-tick possession loop, no pitch grid), so there's a real chance CPU alone is fast enough for the whole project's needs.
6. **GPU port — only if the benchmark says so.** If throughput genuinely constrains the roadmap, the original branch-free vectorization approach still applies and is worth preserving here for that day:

   ```python
   # shapes: everything (N,) where N = 100_000; states are int8/float32
   u = cp.random.random((N, 3), dtype=cp.float32)
   shots     = cp.random.poisson(shot_rate[team], size=N)
   on_target = cp.random.binomial(shots, on_target_ratio[team])
   goals     = cp.random.binomial(on_target, conversion_rate[team])
   ```

   Every conditional becomes a boolean mask or a vectorised distribution draw — never a per-thread `if` — and a NumPy/CuPy parity test (`cp.testing.assert_allclose` at N=10k) stays mandatory if this ever gets built, exactly as it would have under the original design.

**Calibration (do not skip):** simulate every historical fixture as-of its date, compare to outcomes with Brier score and log-loss, and against de-vigged closing odds. The Phase 1 Poisson model is the benchmark to beat — if this doesn't beat Poisson on log-loss, the extra structure isn't earning its complexity yet, and that's a legitimate place to stop (`P2-16`).

**Acceptance criteria:** simulated score distributions match observed distributions on historical data; all analytic test cases match within Monte Carlo error; derived markets are mutually consistent; the CPU-vs-GPU decision is made from a recorded benchmark, not a guess; walk-forward log-loss against both the Poisson baseline and closing odds is reported per division.

---

### Module 4 — Odds Aggregation & Edge Detection

> **Gated on Phase 2.** Nothing in this module starts until the Phase 2 gate (`P2-16`) has passed — everything here costs money or ongoing effort, and is only worth building on top of a model that has already beaten closing prices offline.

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

### Phase 1 — Offline Backtest & Baseline Model
- Everything runs on downloaded CSVs. No APIs, no live data, no spending — the point is to find out whether a model can beat bookmaker closing prices before building any infrastructure to act on one.
- Archive football-data.co.uk (E0–E4), load into DuckDB, audit column coverage per era, canonicalise club names across promotion/relegation, decide on Fjelstul historical depth, produce a data quality report.
- Walk-forward Dixon-Coles-adjusted Poisson (attack/defence strengths, home advantage, time decay), with a deliberate leakage test that must fail loudly.
- Benchmark against de-vigged closing odds (Pinnacle preferred): log-loss, Brier score, a simulated betting backtest, line-movement-as-CLV-proxy, sensitivity across divisions/seasons/thresholds, and overfitting controls via a held-out set touched once.
- **Milestone (`P1-18`):** does the baseline beat closing odds anywhere, and by how much — reported honestly even if the answer is no, since that's the more likely outcome and still a useful finding.

### Phase 2 — Shot-Based Simulation Model
- Open data has no event coordinates, so the zone-transition Markov design isn't buildable here — shots and shots-on-target support a meaningfully richer model than Poisson without needing them.
- Shot-generation rates, shot-quality proxy (no xG), contextual features, feature ablation (Module 2); a NumPy Monte Carlo simulator with analytic correctness tests, full market derivation, and standard-error reporting (Module 3).
- A CPU throughput benchmark decides the GPU question on evidence — a GPU port happens only if that benchmark says it's needed, not by default.
- Build the Module 6 service layer (`M6-01`–`M6-05`) in parallel, so the app has something real to talk to once Phase 3 (if it happens) produces signals.
- Walk-forward backtest against the Phase 1 Poisson baseline and against closing odds, broken out per division — lower divisions attract less bookmaker attention and may be where any edge actually lives.
- **Milestone (`P2-16`):** does the model beat closing odds on held-out data, in any division? This decides whether Phase 3 happens at all, and stopping here is an acceptable outcome, not a failure.

### Phase 3 — Odds Aggregation, De-Vig & Validation Trial
> Gated on Phase 2 (`P2-16`) passing. Everything here costs money or ongoing effort and is only worth building on a model that already beat closing prices offline.
- Multi-bookmaker odds polling, provider normalisation, and a read-only Betfair reference price; multiplicative + Shin de-vig; best-price EV filter against what a user can actually take; signal log.
- Stake guidance (pounds, not a fraction), a simulated track record engine, manual bet logging, per-user ledger, automatic settlement.
- Build the core app screens (`M6-06`–`M6-14`) and the safety/comprehension layer (`M6-15`–`M6-22`) alongside this phase, so the trial is monitored through the app rather than through logs.
- Run the full value loop across a 30-day window, recording simulated results only — no real money from anyone.
- **Milestone:** trial report — signal count, average edge at flagging, CLV distribution, simulated returns and drawdown. Go/no-go gate: positive mean CLV, not simulated profit, is the criterion for sharing the app with anyone.

### Phase 4 — Rollout & Hardening
- Notification delivery (push, email, or Telegram) with per-user alert preferences and quiet hours, since a tool that only helps when someone is actively looking at it will mostly not help.
- Bookmaker and league coverage expansion, driven by what your actual users hold accounts on and want covered.
- Deployment somewhere your friends can reach it, with automated backups and uptime monitoring.
- Friends rollout: onboard users one at a time, watch how they use it, collect feedback in a structured way.
- Reconsider live match/event ingestion here if it earns its place — richer, fresher features (confirmed lineups, current-season form) matter more once the model is actually being acted on, in a way they didn't during the offline validation phases.
- **Milestone:** three users have completed a full week on the app and been debriefed, with no unhandled outages.

### Ongoing analytics track (all phases)
- `analytics/` package: weekly calibration plots (reliability diagrams), CLV tracking, feature drift monitoring, and bankroll variance simulation — simulate the betting record itself to understand realistic drawdowns at different risk settings, so the Settings screen's risk slider labels mean something real rather than being a guess.

---

## Part 6 — Key Risks & Honest Caveats

- **The most likely outcome is that the offline model doesn't beat the market.** EPL closing prices are extremely efficient, and lower-effort proxies (Poisson, shot-based Monte Carlo) beating them is the exception, not the expectation. The Phase 1 and Phase 2 gates exist specifically to find this out for free, before any live infrastructure, odds subscription, or real money is involved — treat a "no" at either gate as the project working correctly, not failing.
- **Historical CSV licensing.** football-data.co.uk's terms and openfootball's public-domain data are fine for personal analysis, but check redistribution terms before sharing derived output; the optional Fjelstul database is explicitly CC BY-SA 4.0 share-alike, which has real consequences if it ends up in anything you distribute.
- **Data quality dominates model sophistication — even offline.** Column coverage varies by season and division; a model quietly trained on a mix of eras with different available features (odds columns, shot data) can look better calibrated than it is. The column-availability audit (`P1-03`) exists to catch this before it contaminates a backtest.
- **Monte Carlo SE:** at N=100k, a 50% probability has SE ≈ 0.16% — fine. But rare events (e.g., 5-3 correct score) have huge relative error; don't flag exotic markets off raw simulation counts without smoothing, and say so honestly in the confidence indicator rather than hiding it.
- **Bookmaker account restrictions.** Bookmakers routinely limit stakes or close the accounts of customers who consistently win — this is standard, well-known industry practice, not a hypothetical edge case. It's a real limit on how useful this tool can be to any one user over time, and users should be told this plainly before they start (`M6-20`), not discover it after their account gets restricted.
- **Odds data licensing & redistribution.** Commercial odds APIs commonly restrict redistributing derived data or signals to third parties — confirm this explicitly before showing anything to friends (`OPS-07`), and don't scrape bookmaker sites directly as a substitute, since that almost always breaches their terms outright.
- **Regulatory position.** Sharing an information-only tool with friends is a different thing from operating a betting product, but the line isn't always obvious — particularly the moment money changes hands for access, or the user base grows past people you know personally. Get this checked (`OPS-08`) before any wider rollout, and revisit it if the shape of the project changes.
- **DuckDB single-writer:** route all writes through one process per database file, or use separate files per domain (market ticks vs. core data) to avoid lock contention between loops.
