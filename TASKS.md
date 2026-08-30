# Build Checklist — Quantitative Football Simulation & Execution Engine

Every line below is a single tickable task. Format is stable and machine-parseable, so
`scripts/import_tasks_to_github.py` can turn this file into GitHub milestones, labels and issues.

**Format:** `- [ ] \`ID\` **Title** — body / done-when.`
Do not change the backticks, bold markers, or the em-dash separator if you intend to run the importer.

Progress: 14 / 110 complete. (Phase 0 complete — foundations and contracts done.)

---

## Phase 0 — Foundations & Contracts {milestone: Phase 0 — Foundations}

### Repo & Tooling {labels: phase-0, infra}

- [x] `P0-01` **Initialise repo and Python environment** — Create the `footquant/` monorepo, pin Python 3.11+, set up `uv` or Poetry with the dependency groups from the roadmap. Done when: `uv sync` installs cleanly on a fresh machine.
- [x] `P0-02` **Configure lint, type and test toolchain** — Add ruff (lint + format), mypy in strict mode, pytest, pytest-asyncio and hypothesis. Register a `gpu` pytest marker. Done when: `ruff check . && mypy . && pytest -m "not gpu"` all pass on the empty scaffold.
- [x] `P0-03` **GitHub Actions CI pipeline** — Workflow running lint, typecheck and CPU-only tests on every push and PR; GPU-marked tests are deselected. Done when: a PR shows a green check.
- [x] `P0-04` **Configuration layer** — `pydantic-settings` loading `config/settings.yaml` and `config/risk.yaml`, with all secrets referenced from environment variables. Ship `.env.example`; add `.env` to `.gitignore`. Done when: config loads and validates in both paper and live modes without any secret in the repo.
- [x] `P0-05` **Structured logging** — structlog emitting JSON with a `run_id` correlation field threaded through every module. Done when: a single simulation run can be reconstructed end-to-end from logs alone.
- [x] `P0-06` **Verify the GPU stack** — Confirm NVIDIA driver, CUDA 12.x and `cupy-cuda12x` on the RTX 3060; write `scripts/gpu_smoke_test.py` that allocates, multiplies and reduces a large array. Done when: the smoke test prints device name, VRAM and a correct result.
- [x] `P0-07` **DuckDB bootstrap and migration runner** — Decide the database file layout (core vs market-tick DBs to avoid single-writer contention), add a plain-SQL migration runner with a `schema_version` table. Done when: migrations apply forward from an empty file and are idempotent.
- [x] `P0-08` **Repo documentation and module boundary rules** — README with setup steps, an `docs/adr/` folder for architecture decisions, and a written rule that modules may import only from `contracts/`. Done when: ADR-001 records the two-loop architecture decision.

### Data Contracts {labels: phase-0, contracts}

- [x] `P0-09` **Contracts: events** — `RawMatchEvent`, `PlayerMatchStat`, `Lineup`, `RefereeProfile` as Pydantic v2 models with field validators. Done when: models reject malformed rows in unit tests.
- [x] `P0-10` **Contracts: state** — `TeamStateMatrix`, `PlayerVector`, including shape and simplex constraints expressed as validators. Done when: a non-normalised transition matrix raises a validation error.
- [x] `P0-11` **Contracts: simulation** — `SimRequest`, `SimResult`, `FairOdds`, carrying Monte Carlo standard error alongside every probability. Done when: `SimResult` probabilities are asserted to sum to 1 within tolerance.
- [x] `P0-12` **Contracts: market** — `OddsTick`, `DeviggedMarket`, `EVSignal` with explicit source and timestamp fields for staleness checks. Done when: models round-trip through JSON without loss.
- [x] `P0-13` **Contracts: execution** — `LoggedBet`, `SimulatedSignalResult`, `LedgerEntry`, `Settlement` (no automated order/fill shape — there's no order book in this design) with a strict status enum and monetary values as `Decimal`. Done when: float money is impossible by construction.
- [x] `P0-14` **Contract-to-DuckDB table generator** — Utility that derives table DDL from Pydantic models, plus a round-trip test writing and reading every contract type. Done when: schema drift between models and tables is caught by a test.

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

## Phase 3 — Odds Comparison & Value Detection {milestone: Phase 3 — Odds & Value Detection}

### Module 4 — Odds Aggregation & Edge Detection {labels: phase-3, module-4, market}

- [ ] `P3-01` **Choose an odds data provider** — Evaluate options (The Odds API, OddsJam, similar) on UK bookmaker coverage, update frequency, licensing terms and cost. Users bet at Ladbrokes, Unibet, bet365 and others, so the feed must cover the books they actually use. Done when: the choice and its licence terms are documented in `docs/adr/`.
- [ ] `P3-02` **Odds ingestion client** — Polling client on a 30 to 60 second cadence with a request budget that stays inside the provider's quota. Sub-second streaming is unnecessary now that nothing is executed automatically. Done when: a full match day is covered without exceeding quota.
- [ ] `P3-03` **Bookmaker and market normalisation** — Map provider bookmaker names and market types onto internal identifiers, handling books that quote different market sets. Done when: the same market from three bookmakers lands in one comparable row.
- [ ] `P3-04` **Fixture to odds mapping** — Link internal fixture IDs to provider event IDs, with fuzzy team-name resolution and a manual override table. Done when: a full gameweek maps with zero unresolved fixtures.
- [ ] `P3-05` **Odds history persistence** — Store every observed price per bookmaker with timestamps, so closing prices and line movement can be reconstructed later. Done when: a match's full price history is queryable after the fact.
- [ ] `P3-06` **Exchange reference price (read only)** — Pull Betfair exchange prices purely as a fair-value benchmark, never for betting. Exchange prices are the best available estimate of true probability and are what closing line value is measured against. Done when: exchange and bookmaker prices sit side by side for the same market.
- [ ] `P3-07` **Multiplicative de-vigging** — Normalise a bookmaker's implied probabilities by their sum to strip the built-in margin. Done when: unit tests match hand-computed examples.
- [ ] `P3-08` **Shin's method de-vigging** — Root-find the insider-trading proportion for a better margin estimate on books with strong favourite-longshot bias. Done when: it converges on realistic books and degrades gracefully when it cannot.
- [ ] `P3-09` **Best-price selection** — For each market, identify the best price available across all covered bookmakers, recording which book offers it. Done when: every signal names the specific bookmaker and price it refers to.
- [ ] `P3-10` **Expected value calculation** — Compare the model's probability against the best available bookmaker price, not the exchange price, since that is the price a user can actually take. Done when: EV is recomputed on every odds refresh.
- [ ] `P3-11` **Signal filters** — Minimum edge threshold, model confidence gate based on simulation standard error, and staleness rejection for prices older than the refresh window. Done when: each filter is independently toggleable and unit-tested.
- [ ] `P3-12` **Signal log** — Persist every evaluation, flagged or not, with model probability, each bookmaker's price, the derived edge and all timestamps. Done when: the validation trial can be analysed from this table alone.

### Module 5 — Validation & Bet Tracking {labels: phase-3, module-5, tracking}

- [ ] `P3-13` **Stake guidance calculator** — Fractional Kelly translated into a suggested stake in pounds against the user's stated bankroll, clamped by their own limits. Guidance only; the user places the bet themselves. Done when: the suggestion is always shown in pounds, never as a fraction.
- [ ] `P3-14` **Simulated track record engine** — Record what every flagged signal would have returned at the best price available when it fired, with no money involved. This is how the model is validated before anyone risks anything. Done when: a full simulated record settles automatically from results.
- [ ] `P3-15` **Manual bet logging** — Let a user record a bet they actually placed: bookmaker, selection, price taken, stake, timestamp. Prices vary by book and by the moment, so the logged price is what counts, not the price the app suggested. Done when: a logged bet can differ from the signal and still settle correctly.
- [ ] `P3-16` **Automatic settlement** — Settle both simulated and user-logged bets from ingested full-time results, handling voids and abandoned fixtures. Done when: no partially-settled state is reachable.
- [ ] `P3-17` **Per-user ledger** — Separate bankroll, logged bets and history per user, with no shared funds and no pooled positions. Done when: one user's record is invisible to another.
- [ ] `P3-18` **Ledger invariant tests** — Property tests asserting each user's balance equals starting bankroll plus settled returns minus staked amounts at every step. Done when: the invariant holds under randomised ordering.
- [ ] `P3-19` **Closing line value calculation** — For each signal, compare the price taken against the closing exchange price. Done when: CLV is computed for both simulated and logged bets.
- [ ] `P3-20` **30-day validation trial** — Run the full pipeline across a 30-day window recording simulated results only, with no real money from anyone. Done when: 30 days elapse with documented uptime.
- [ ] `P3-21` **Go/no-go report** — Signal count, average edge at flagging, CLV distribution and simulated returns with drawdown. Done when: the decision to share the app with anyone rests on positive mean CLV, not on simulated profit.

---

## Module 6 — App & Interface {milestone: Module 6 — App & Interface}

> Build the service layer (M6-01 to M6-05) during Phase 2, so the UI has something to talk to.
> Build the screens alongside Phase 3, so the validation trial is monitored through the app rather than through logs.

### Service Layer {labels: module-6, ui, backend}

- [ ] `M6-01` **Service package skeleton** — Create `footquant/services/` holding all read and command logic. The UI must contain no business logic at all, so a later React frontend can reuse this package unchanged. Done when: no database query or model call exists in any UI file.
- [ ] `M6-02` **Read services** — Query functions for upcoming fixtures, match predictions, current value signals with their bookmaker, a user's logged bets and their performance summary. Done when: each returns a plain data object the UI can render without further computation.
- [ ] `M6-03` **Command services** — Log a bet, edit or delete a logged bet, set bankroll and limits, adjust alert preferences. There is no place-bet command; the app never touches a betting account. Done when: commands validate input and return readable errors rather than exceptions.
- [ ] `M6-04` **Plain-language translation module** — One central place converting numbers into sentences: probabilities into "about 6 times in 10", edge into "Unibet is offering roughly 4% better than we think it should be", risk settings into "Cautious / Balanced / Aggressive". Done when: no raw probability or statistical term appears anywhere in the UI, and the wording is unit-tested.
- [ ] `M6-05` **System health service** — Single status object answering: are odds updating, when did data last refresh, when did the model last run. Done when: a stalled odds feed is detectable within two minutes.

### Core Screens {labels: module-6, ui}

- [ ] `M6-06` **App scaffold and navigation** — Streamlit app with a clear sidebar: Home, Matches, Value Bets, My Bets, Performance, Settings. Done when: someone unfamiliar with the project can find every screen without instruction.
- [ ] `M6-07` **Simple login and per-user separation** — Lightweight authentication with a separate bankroll, bet history and settings per user. Done when: one user cannot see another's bets.
- [ ] `M6-08` **Home / status screen** — Traffic-light health summary in plain words ("Odds updated 40 seconds ago", "Odds feed stalled 6 minutes ago"), plus today's flagged bets at a glance. Done when: problems are obvious without reading a log.
- [ ] `M6-09` **Matches screen** — Upcoming fixtures with the model's view in words and a visual probability bar, not a table of decimals. Done when: a non-technical reader can state what the model expects from one glance.
- [ ] `M6-10` **Match detail screen** — One fixture in depth: predicted outcome with an explicit uncertainty range, how confident the model is, and what each bookmaker is currently offering. Done when: the range is more prominent than the point estimate.
- [ ] `M6-11` **Value Bets screen** — Current signals showing which bookmaker has the price, what that price is, the suggested stake in pounds and a plain explanation of why it was flagged. Include a deep link to the bookmaker where the provider supplies one. Done when: a user in a pub can act on a signal from their phone in under a minute.
- [ ] `M6-12` **My Bets screen** — Quick bet-logging form, open and settled bets, running balance and win/loss history. Logging must be fast enough to do at the bar. Done when: a bet can be logged in three taps or fewer.
- [ ] `M6-13` **Performance screen** — Track record over time, how accurate past predictions turned out, and closing line value explained in words ("the market moved toward our price 62% of the time, which suggests we are finding real value"). Done when: model accuracy is shown on the same screen as its predictions.
- [ ] `M6-14` **Settings screen** — Bankroll, risk appetite as a labelled slider showing the resulting stake in pounds, personal limits and alert preferences. Done when: no setting is a bare number without its practical consequence shown.

### Safety & Comprehension {labels: module-6, ui, safety}

- [ ] `M6-15` **Advice-only framing** — Make it unmistakable throughout that the app suggests and tracks but never places bets, and that all money decisions stay with the user. Done when: the framing is visible on the Value Bets screen, not buried in a terms page.
- [ ] `M6-16` **Uncertainty display standard** — A shared component rendering every projection as a range, never a single number, applied consistently across all screens. Done when: no screen displays a bare expected profit figure.
- [ ] `M6-17` **Honest confidence indicators** — Show when the model is unsure, when data is thin or stale, and when a flagged edge is within noise. Done when: low-confidence signals are visually distinct from strong ones.
- [ ] `M6-18` **Personal limits and reminders** — Self-imposed stake and loss limits, session-length reminders, a cooling-off period and a self-exclusion switch that hides all signals. Done when: limits are enforced in the service layer, not just in the UI.
- [ ] `M6-19` **Onboarding and explainer content** — A short first-run walkthrough covering what the app does, what it cannot know, why losing runs are expected even when the model works, and that the model may have no edge at all. Done when: it links to GamCare and the National Gambling Helpline.
- [ ] `M6-20` **Account-limiting guidance** — Explain plainly that bookmakers routinely restrict or close accounts of consistently winning customers, and what that means in practice. Done when: users understand this before they start, not after.
- [ ] `M6-21` **Mobile layout and accessibility pass** — Check every screen on a phone-sized viewport, verify colour contrast and that no meaning is carried by colour alone. Done when: all screens are usable one-handed on a phone.
- [ ] `M6-22` **Usability test with a non-technical friend** — Watch someone unfamiliar with betting models use the app unaided and note every point of confusion. Done when: findings are written up and the top three issues are fixed.

---

## Phase 4 — Rollout & Hardening {milestone: Phase 4 — Rollout & Hardening}

### Notifications & Coverage {labels: phase-4, rollout}

- [ ] `P4-01` **Notification delivery** — Push, email or Telegram alerts when a signal fires, since a tool that only helps when you are looking at it will mostly not help. Done when: an alert arrives within a minute of a signal firing.
- [ ] `P4-02` **Alert preferences and quiet hours** — Per-user thresholds, per-league filters and quiet hours, defaulting to conservative settings. Done when: nobody is woken at 3am by a Bundesliga signal.
- [ ] `P4-03` **Bookmaker coverage expansion** — Extend beyond the initial set to cover the books your users actually hold accounts with. Done when: every user's main bookmaker is covered.
- [ ] `P4-04` **League coverage expansion** — Add competitions beyond the Premier League once the model is validated on it. Done when: a new league can be added by configuration plus a data backfill, with no code changes.
- [ ] `P4-05` **Deployment** — Host the app somewhere your friends can reach it, with automated backups of the database. Done when: a restore drill succeeds from backup alone.
- [ ] `P4-06` **Uptime monitoring** — External check confirming the app is up and odds are fresh, alerting you when they are not. Done when: a deliberate outage triggers an alert within five minutes.
- [ ] `P4-07` **Friends rollout and feedback loop** — Onboard users one at a time, watch how they use it, and collect feedback in a structured way. Done when: three users have completed a full week and been debriefed.

---

## Ongoing — Analytics, Ops & Compliance {milestone: Ongoing — Analytics & Ops}

### Analytics {labels: ongoing, analytics}

- [ ] `OPS-01` **Weekly calibration job** — Reliability diagrams and rolling accuracy by market type. Done when: the report generates unattended and is archived.
- [ ] `OPS-02` **CLV tracking dashboard** — Rolling closing line value distribution, the primary evidence of genuine edge. Done when: the CLV trend is visible at a glance.
- [ ] `OPS-03` **Feature drift monitoring** — Alert when model parameters shift beyond expected bounds, whether from a tactical change mid-season or a data provider changing their schema. Done when: a simulated provider outage triggers the alert.
- [ ] `OPS-04` **Bankroll variance simulation** — Simulate the betting record itself to estimate realistic drawdowns at different risk settings, so the slider labels mean something. Done when: each risk level has a documented expected worst month.
- [ ] `OPS-05` **Backup and restore** — Scheduled backups of the database and user ledgers with a tested restore procedure. Done when: a restore drill succeeds from backup alone.
- [ ] `OPS-06` **Alerting** — Notifications for stalled odds feeds, failed model runs and settlement failures. Done when: each alert type has fired at least once in a drill.

### Compliance & Housekeeping {labels: ongoing, compliance}

- [ ] `OPS-07` **Odds data licensing review** — Confirm your provider's terms permit sharing derived signals with other people, since redistribution restrictions are common and scraping bookmaker sites directly usually breaches their terms. Done when: the position is documented in `docs/compliance.md`.
- [ ] `OPS-08` **Regulatory position check** — Take advice on where an information-only tool shared with friends sits relative to UK gambling regulation, particularly if money ever changes hands for access. Done when: the position is documented and revisited before any wider sharing.
- [ ] `OPS-09` **Data provider licence review** — Confirm each football data source permits your intended use. Done when: each provider's position is recorded.
