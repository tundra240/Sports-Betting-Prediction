# Build Checklist — Quantitative Football Simulation & Execution Engine

Every line below is a single tickable task. Format is stable and machine-parseable, so
`scripts/import_tasks_to_github.py` can turn this file into GitHub milestones, labels and issues.

**Format:** `- [ ] \`ID\` **Title** — body / done-when.`
Do not change the backticks, bold markers, or the em-dash separator if you intend to run the importer.

Progress: 0 / 93 complete.

---

## Phase 0 — Foundations & Contracts {milestone: Phase 0 — Foundations}

### Repo & Tooling {labels: phase-0, infra}

- [ ] `P0-01` **Initialise repo and Python environment** — Create the `footquant/` monorepo, pin Python 3.11+, set up `uv` or Poetry with the dependency groups from the roadmap. Done when: `uv sync` installs cleanly on a fresh machine.
- [ ] `P0-02` **Configure lint, type and test toolchain** — Add ruff (lint + format), mypy in strict mode, pytest, pytest-asyncio and hypothesis. Register a `gpu` pytest marker. Done when: `ruff check . && mypy . && pytest -m "not gpu"` all pass on the empty scaffold.
- [ ] `P0-03` **GitHub Actions CI pipeline** — Workflow running lint, typecheck and CPU-only tests on every push and PR; GPU-marked tests are deselected. Done when: a PR shows a green check.
- [ ] `P0-04` **Configuration layer** — `pydantic-settings` loading `config/settings.yaml` and `config/risk.yaml`, with all secrets referenced from environment variables. Ship `.env.example`; add `.env` to `.gitignore`. Done when: config loads and validates in both paper and live modes without any secret in the repo.
- [ ] `P0-05` **Structured logging** — structlog emitting JSON with a `run_id` correlation field threaded through every module. Done when: a single simulation run can be reconstructed end-to-end from logs alone.
- [ ] `P0-06` **Verify the GPU stack** — Confirm NVIDIA driver, CUDA 12.x and `cupy-cuda12x` on the RTX 3060; write `scripts/gpu_smoke_test.py` that allocates, multiplies and reduces a large array. Done when: the smoke test prints device name, VRAM and a correct result.
- [ ] `P0-07` **DuckDB bootstrap and migration runner** — Decide the database file layout (core vs market-tick DBs to avoid single-writer contention), add a plain-SQL migration runner with a `schema_version` table. Done when: migrations apply forward from an empty file and are idempotent.
- [ ] `P0-08` **Repo documentation and module boundary rules** — README with setup steps, an `docs/adr/` folder for architecture decisions, and a written rule that modules may import only from `contracts/`. Done when: ADR-001 records the two-loop architecture decision.

### Data Contracts {labels: phase-0, contracts}

- [ ] `P0-09` **Contracts: events** — `RawMatchEvent`, `PlayerMatchStat`, `Lineup`, `RefereeProfile` as Pydantic v2 models with field validators. Done when: models reject malformed rows in unit tests.
- [ ] `P0-10` **Contracts: state** — `TeamStateMatrix`, `PlayerVector`, including shape and simplex constraints expressed as validators. Done when: a non-normalised transition matrix raises a validation error.
- [ ] `P0-11` **Contracts: simulation** — `SimRequest`, `SimResult`, `FairOdds`, carrying Monte Carlo standard error alongside every probability. Done when: `SimResult` probabilities are asserted to sum to 1 within tolerance.
- [ ] `P0-12` **Contracts: market** — `OddsTick`, `DeviggedMarket`, `EVSignal` with explicit source and timestamp fields for staleness checks. Done when: models round-trip through JSON without loss.
- [ ] `P0-13` **Contracts: execution** — `Order`, `Fill`, `LedgerEntry`, `Settlement` with a strict status enum and monetary values as `Decimal`. Done when: float money is impossible by construction.
- [ ] `P0-14` **Contract-to-DuckDB table generator** — Utility that derives table DDL from Pydantic models, plus a round-trip test writing and reading every contract type. Done when: schema drift between models and tables is caught by a test.

---

## Phase 1 — Data Foundation & Poisson Baseline {milestone: Phase 1 — Data & Poisson Baseline}

### Module 1 — Ingestion & Storage {labels: phase-1, module-1, data}

- [ ] `P1-01` **Provider plugin interface** — Abstract `IngestWorker` base class defining `fetch()`, `parse()` and `watermark_key()` so each data source is a drop-in plugin. Done when: two providers implement it without changing core code.
- [ ] `P1-02` **Rate limiter and retry utility** — Token-bucket limiter per provider plus `tenacity` exponential backoff with jitter and an `asyncio.Semaphore` concurrency cap. Done when: a simulated 429 storm is handled without data loss.
- [ ] `P1-03` **StatsBomb open-data loader** — Ingest free historical event data for development and backtesting before paying for a live feed. Done when: event-level data for at least one full competition is queryable.
- [ ] `P1-04` **Live-capable fixtures and results provider** — Integrate football-data.org or API-Football for fixtures, scores and full-time results. Done when: today's and next week's EPL fixtures land in `core_fixtures`.
- [ ] `P1-05` **Lineups and referee ingestion** — Poll confirmed starting XIs (they publish around one hour before kickoff) and referee assignment/tendency data. Done when: confirmed lineups are stored with the timestamp they became available.
- [ ] `P1-06` **Raw archive and core upsert layer** — Write verbatim responses to `raw_*` tables and validated contracts to `core_*` using `INSERT ... ON CONFLICT DO UPDATE` keyed on `(provider, match_id, event_seq)`. Done when: re-running ingestion produces zero duplicate rows.
- [ ] `P1-07` **Watermark and resume mechanism** — `ingest_watermark` table tracking each provider's cursor so a killed worker resumes cleanly. Done when: SIGKILL mid-backfill then restart loses nothing and repeats nothing.
- [ ] `P1-08` **Backfill five or more EPL seasons** — Run the full historical load and produce a data quality report covering null rates, missing fixtures, duplicate events and xG coverage. Done when: the report shows no unexplained gaps.
- [ ] `P1-09` **Scheduler entrypoint for the slow loop** — `scripts/run_ingest.py` driving APScheduler jobs at appropriate cadences per provider. Done when: it runs unattended for 48 hours without intervention.
- [ ] `P1-10` **Ingestion test suite** — Fixture-based replay tests using recorded API responses, plus an explicit idempotency test. Done when: tests run offline with no network access.

### Poisson Baseline Model {labels: phase-1, modelling}

- [ ] `P1-11` **Attack and defence strength estimation** — Fit per-team attack/defence coefficients and home advantage by maximum likelihood, with exponential time decay (half-life around ten matches). Done when: coefficients are stable and interpretable across seasons.
- [ ] `P1-12` **Dixon-Coles low-score correction** — Apply the dependency adjustment for 0-0, 1-0, 0-1 and 1-1 scorelines. Done when: fitted low-score frequencies match empirical frequencies.
- [ ] `P1-13` **Score matrix to market probabilities** — Convert the bivariate score grid into 1X2, over/under and both-teams-to-score probabilities. Done when: derived markets are internally consistent and sum correctly.
- [ ] `P1-14` **Walk-forward backtest harness** — As-of-date evaluation that guarantees no future data leaks into any fitted parameter. Done when: a leakage test with a deliberately shuffled date column fails loudly.
- [ ] `P1-15` **Calibration metrics module** — Log-loss, Brier score and reliability curves, comparable across models. Done when: metrics are reproducible from stored predictions alone.
- [ ] `P1-16` **Phase 1 milestone report** — Poisson performance on a held-out season versus market closing prices. Done when: the report is committed to `docs/reports/` with the gap to market quantified.

---

## Phase 2 — State Matrices & GPU Simulation {milestone: Phase 2 — GPU Simulation Engine}

### Module 2 — Feature & State Matrices {labels: phase-2, module-2, features}

- [ ] `P2-01` **Possession chain reconstruction** — Rebuild continuous possession sequences from the raw event stream, handling set pieces, stoppages and substitutions. Done when: chain lengths and counts match published match statistics within tolerance.
- [ ] `P2-02` **Zone grid definition and event mapping** — Choose the grid (start with three thirds, optionally 3x3 lanes) and map every event coordinate to a zone. Done when: zone occupancy distributions look sane against pitch heat maps.
- [ ] `P2-03` **Transition matrix estimation** — Per-team zone-to-zone transition probabilities from possession chains. Done when: every row is a valid simplex.
- [ ] `P2-04` **Shot and conversion vectors** — P(shot | zone) and P(goal | shot, zone), anchored on xG rather than raw conversion. Done when: implied goals per match reconcile with actual goals per match.
- [ ] `P2-05` **Turnover and defensive pressure matrix** — P(possession lost in zone) as a function of the opponent's defensive intensity in that zone. Done when: strong pressing teams are visibly separated from passive teams.
- [ ] `P2-06` **Fatigue decay fitting** — Fit a multiplicative decay on pressing and turnover parameters against match minute, per team. Done when: fitted second-half deltas match observed deltas.
- [ ] `P2-07` **Empirical-Bayes shrinkage and time weighting** — Shrink every team parameter toward the league prior weighted by sample size (tune k in the 300-600 possession range) with exponential recency weighting. Done when: out-of-sample log-loss improves versus unshrunk estimates.
- [ ] `P2-08` **Context modifiers** — Home advantage, rest days, lineup-strength delta against the season-typical XI, and referee foul/card tendency. Done when: each modifier is individually ablatable via config.
- [ ] `P2-09` **State matrix validation** — `StateMatrixBuilder.validate()` asserting shapes, simplex rows and parameter bounds before anything reaches the GPU. Done when: injected corrupt matrices are caught at build time, not at simulation time.
- [ ] `P2-10` **Materialise and benchmark state matrices** — Write `mart_state_matrices` as fixed-shape float32 arrays keyed by team and as-of date. Done when: any (team, date) snapshot materialises in under 50ms.

### Module 3 — GPU Simulation Engine {labels: phase-2, module-3, gpu}

- [ ] `P2-11` **NumPy reference simulator** — Readable, correct, single-threaded tick-loop implementation of the Markov possession model. Done when: it produces sensible 1X2 probabilities for a known fixture.
- [ ] `P2-12` **Analytic correctness tests** — Degenerate inputs with closed-form answers (zero shot probability, certain conversion, symmetric teams) to pin the simulator's behaviour. Done when: all analytic cases match within Monte Carlo error.
- [ ] `P2-13` **CuPy port of the tick kernel** — Branch-free vectorised implementation using boolean masks and arithmetic instead of any per-thread conditional. Done when: no `if` statement exists inside the tick loop.
- [ ] `P2-14` **RNG strategy** — Philox generator with a block-generation scheme sized against the 12GB VRAM budget; decide between per-tick and pre-generated blocks by measurement. Done when: RNG cost is a measured, documented fraction of total runtime.
- [ ] `P2-15` **Inverse-CDF categorical sampling** — Vectorised zone-transition sampling from precomputed cumulative transition matrices. Done when: sampled zone frequencies match the input matrix.
- [ ] `P2-16` **On-device reductions** — Compute 1X2, an 8x8 correct-score histogram, over/under lines and BTTS entirely on the GPU, returning only small arrays. Done when: host receives kilobytes, not megabytes, per fixture.
- [ ] `P2-17` **CPU/GPU parity test** — Assert NumPy and CuPy backends agree within Monte Carlo tolerance at N=10,000 with a fixed seed. Done when: the test is part of the GPU-marked CI job.
- [ ] `P2-18` **Benchmark and optimise to target** — Time with CUDA events (not wall clock) and tune until 100,000 full-match simulations complete in under 1.5 seconds. Done when: the benchmark is committed and reproducibly under target.
- [ ] `P2-19` **VRAM residency and transfer minimisation** — Keep team state matrices persistently on device; stream only lineup updates up and scalar summaries down. Done when: profiling shows PCIe traffic is negligible per run.
- [ ] `P2-20` **Monte Carlo standard error reporting** — Attach an SE to every returned probability and flag markets where relative error is too high to bet (notably exotic correct scores). Done when: `SimResult` consumers can filter on SE.
- [ ] `P2-21` **Phase 2 gate report** — Walk-forward backtest of the Markov-Monte Carlo engine against the Poisson baseline on held-out data. Done when: the report shows Markov-MC log-loss is at or below baseline, or documents why the extra complexity is not yet earning its keep.

---

## Phase 3 — Market Engine & Paper Trading {milestone: Phase 3 — Odds, De-Vig & Paper Trial}

### Module 4 — Odds & Edge Detection {labels: phase-3, module-4, market}

- [ ] `P3-01` **Exchange WebSocket client** — Streaming connection with heartbeat, reconnect with backoff, and gap detection on sequence numbers. Done when: a forced disconnect recovers automatically without losing book state.
- [ ] `P3-02` **In-memory order book state** — Per-market book maintained from incremental stream updates, exposing best back/lay with available size. Done when: reconstructed book matches a REST snapshot taken at the same moment.
- [ ] `P3-03` **Tick persistence** — Batched writes of raw odds ticks to DuckDB every one to two seconds for later backtesting. Done when: a full match day of ticks is stored without stalling the fast loop.
- [ ] `P3-04` **Fixture to market and selection ID mapping** — Mapping table linking internal fixture IDs to exchange market and selection IDs, with fuzzy team-name resolution and a manual override table. Done when: a full gameweek maps with zero unresolved fixtures.
- [ ] `P3-05` **Multiplicative de-vigging** — Normalise implied probabilities by their sum. Done when: unit tests match hand-computed examples.
- [ ] `P3-06` **Shin's method de-vigging** — Solve for the insider-trading proportion z with a `scipy.optimize.brentq` root find. Done when: it converges on realistic books and falls back gracefully when it cannot.
- [ ] `P3-07` **Exchange mid-price estimator** — Third true-probability estimate from the back/lay midpoint net of commission, since exchange books are already close to vigless. Done when: all three estimators are logged side by side for comparison.
- [ ] `P3-08` **Expected value calculation** — `EV = p_model * odds - 1` computed against the best actually available back price with size, never the last traded price. Done when: EV is recomputed on every relevant book update.
- [ ] `P3-09` **Signal filters** — EV at or above 3%, minimum liquidity at price, Monte Carlo SE gate, and staleness rejection for both the odds tick and the simulation snapshot. Done when: each filter can be independently toggled and is unit-tested.
- [ ] `P3-10` **Signal log** — Persist every evaluation, fired or not, with model probability, market probability, EV and all timestamps. Done when: the 30-day trial can be fully analysed from this table alone.
- [ ] `P3-11` **Latency benchmark** — Measure tick-to-signal latency end to end. Done when: p99 is under 100ms in paper mode.

### Module 5 — Risk Sizing & Paper Execution {labels: phase-3, module-5, execution}

- [ ] `P3-12` **Kelly sizing module** — Fractional Kelly with the fraction from `risk.yaml`, clamped by per-bet liability cap and floored at the exchange minimum stake. Bankroll is re-read from the ledger before every bet, never cached. Done when: property tests confirm stake never exceeds the cap.
- [ ] `P3-13` **Ledger schema and migrations** — `ledger_balance`, `orders`, `fills`, `settlements` tables with foreign keys and status constraints. Done when: migrations apply and the schema matches the execution contracts.
- [ ] `P3-14` **Shared ExecutionEngine interface** — One abstract interface implemented by both paper and live engines so the fast loop is agnostic to mode. Done when: swapping implementations requires only a config change.
- [ ] `P3-15` **Paper fill simulation** — Apply configurable artificial latency, then fill against the book as it stood at that later timestamp; support partial fills and resting or lapsing the remainder. Done when: fill behaviour is reproducible from stored ticks.
- [ ] `P3-16` **Commission model** — 2% (configurable) on net market winnings, applied at settlement in the exchange's manner. Done when: worked examples match Betfair's published calculation.
- [ ] `P3-17` **Automated settlement worker** — Slow-loop job resolving open orders from ingested full-time results, handling wins, losses, voids and abandoned fixtures in a single atomic transaction. Done when: no partially-settled state is reachable.
- [ ] `P3-18` **Ledger invariant property tests** — Hypothesis-driven test over 10,000 randomised orders asserting balance equals initial plus net settlements minus open liabilities at every step. Done when: the invariant holds under adversarial ordering.
- [ ] `P3-19` **Fast-loop orchestrator** — `scripts/run_fastloop.py` wiring stream, de-vig, EV filter, Kelly and execution into one supervised asyncio process with graceful shutdown. Done when: Ctrl-C leaves no orphaned open orders.
- [ ] `P3-20` **Run the 30-day paper trial** — Operate the fast loop across a full 30-day EPL window with monitoring and a daily health check. Done when: 30 days elapse with documented uptime and any outages explained.
- [ ] `P3-21` **Closing line value analysis and go/no-go gate** — Compute CLV per signal (did the market move toward your price by kickoff?), plus signal count, mean EV at placement, simulated PnL and maximum drawdown. Done when: the decision to proceed is made on mean CLV, not on PnL.

---

## Phase 4 — Live Exchange Integration {milestone: Phase 4 — Live Integration & Guardrails}

### Live Execution {labels: phase-4, module-5, execution, live}

- [ ] `P4-01` **Betfair certificate authentication** — Cert-based login and session keep-alive via `betfairlightweight`, with credentials sourced only from environment variables. Done when: sessions refresh automatically over a 24-hour run.
- [ ] `P4-02` **Market catalogue synchronisation** — Scheduled pull of market catalogues to keep the fixture-to-market mapping current as markets open and close. Done when: newly opened markets appear without manual intervention.
- [ ] `P4-03` **Order placement and cancellation** — Place, cancel and query orders through the live API behind the shared ExecutionEngine interface. Done when: an integration test against the Betfair delayed app key succeeds.
- [ ] `P4-04` **Guardrail: daily stop-loss** — Refuse all new orders once realised plus unrealised daily loss reaches the configured cap, enforced in code independently of config validation. Done when: a simulated losing day halts trading at the correct threshold.
- [ ] `P4-05` **Guardrail: liability and exposure caps** — Per-bet liability limit and per-market aggregate exposure limit, checked before every placement. Done when: attempts to breach either are rejected and logged.
- [ ] `P4-06` **Guardrail: API rate limiter** — Respect Betfair transaction limits, since exceeding them incurs charges. Done when: sustained load stays under the documented threshold.
- [ ] `P4-07` **Guardrail: kill switch** — File or environment flag checked immediately before every order placement, killing all new activity instantly. Done when: flipping the switch stops placement within one loop iteration.
- [ ] `P4-08` **Mode gating** — `mode: paper` is the default; live mode requires an explicit second confirmation environment variable. Done when: live mode cannot be entered by a single config edit.
- [ ] `P4-09` **Shadow mode run** — One to two weeks of live prices with paper fills to validate the live plumbing without capital at risk. Done when: shadow signals reconcile against what live execution would have done.
- [ ] `P4-10` **Position reconciliation job** — Periodic comparison of exchange-reported positions against the local ledger, alerting on any divergence. Done when: an artificially injected mismatch triggers an alert.
- [ ] `P4-11` **Minimum-stake live run** — 100 live bets at minimum stake with full audit logging. Done when: complete with zero guardrail violations and reconciled books.
- [ ] `P4-12` **Incident runbook and audit export** — Written runbook for stream loss, stale simulations, guardrail trips and reconciliation failures, plus a one-command audit log export. Done when: someone other than you could follow it.

---

## Ongoing — Analytics, Ops & Compliance {milestone: Ongoing — Analytics & Ops}

### Analytics {labels: ongoing, analytics}

- [ ] `OPS-01` **Weekly calibration job** — Reliability diagrams and rolling log-loss/Brier by market type. Done when: the report generates unattended and is archived.
- [ ] `OPS-02` **CLV tracking dashboard** — Rolling closing line value distribution, the primary evidence of genuine edge. Done when: CLV trend is visible at a glance.
- [ ] `OPS-03` **Feature drift monitoring** — Alert when state-matrix parameters shift beyond expected bounds (mid-season tactical change, provider schema change, data outage). Done when: a simulated provider outage triggers the alert.
- [ ] `OPS-04` **Bankroll variance simulation** — Monte Carlo the betting record itself to estimate expected drawdown at 0.25K versus 0.50K before committing to a fraction. Done when: the chosen Kelly fraction is justified by simulated drawdown tolerance, not by preference.
- [ ] `OPS-05` **Backup and restore** — Scheduled backup of DuckDB files and the ledger, with a tested restore procedure. Done when: a restore drill succeeds from backup alone.
- [ ] `OPS-06` **Alerting** — Notifications for stream disconnects, stale simulations, guardrail trips and settlement failures. Done when: each alert type has fired at least once in a drill.

### Compliance & Housekeeping {labels: ongoing, compliance}

- [ ] `OPS-07` **Review exchange API terms and app key tier** — Confirm current Betfair developer programme rules, app key tier, transaction charges and personal account terms before live trading. Done when: findings are documented in `docs/compliance.md`.
- [ ] `OPS-08` **Data provider licence review** — Confirm that each data source permits your intended use, including any redistribution or commercial restrictions. Done when: each provider's licence position is recorded.
- [ ] `OPS-09` **Record-keeping for tax and audit** — Exportable record of every stake, settlement and balance change. Done when: a full-year export produces a clean, reconciled statement.
