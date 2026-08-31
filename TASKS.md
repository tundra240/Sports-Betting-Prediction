# Build Checklist — Quantitative Football Simulation & Execution Engine

Every line below is a single tickable task. Format is stable and machine-parseable, so
`scripts/import_tasks_to_github.py` can turn this file into GitHub milestones, labels and issues.

**Format:** `- [ ] \`ID\` **Title** — body / done-when.`
Do not change the backticks, bold markers, or the em-dash separator if you intend to run the importer.

Progress: 32 / 107 complete. (Phase 0 and Phase 1 complete. Phase 1 gate: the baseline does NOT beat closing odds — see docs/reports/phase1_gate_report.md. Proceeding to Phase 2 per the roadmap, which isn't blocked by this result.)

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
- [x] `P0-10` **Contracts: state** — `TeamStateMatrix` (a per-team shot-generation profile — no zone-transition matrix, since offline CSV data has no event coordinates) and `PlayerVector`, with bounds expressed as validators. Done when: a shot-quality ratio outside [0, 1] raises a validation error.
- [x] `P0-11` **Contracts: simulation** — `SimRequest`, `SimResult`, `FairOdds`, carrying Monte Carlo standard error alongside every probability. Done when: `SimResult` probabilities are asserted to sum to 1 within tolerance.
- [x] `P0-12` **Contracts: market** — `OddsTick`, `DeviggedMarket`, `EVSignal` with explicit source and timestamp fields for staleness checks. Done when: models round-trip through JSON without loss.
- [x] `P0-13` **Contracts: execution** — `LoggedBet`, `SimulatedSignalResult`, `LedgerEntry`, `Settlement` (no automated order/fill shape — there is no order book in this design) with a strict status enum and monetary values as `Decimal`. Done when: float money is impossible by construction.
- [x] `P0-14` **Contract-to-DuckDB table generator** — Utility that derives table DDL from Pydantic models, plus a round-trip test writing and reading every contract type. Done when: schema drift between models and tables is caught by a test.

---

## Phase 1 — Offline Backtest & Baseline Model {milestone: Phase 1 — Offline Backtest}

> Everything here runs on downloaded CSV files. No APIs, no live data, no spending.
> The point of this phase is to find out whether a model can beat bookmaker closing prices
> before you build any infrastructure to act on one.

### Data Assembly {labels: phase-1, data, offline}

- [x] `P1-01` **Archive the football-data.co.uk CSVs** — Fetch script pulling E0, E1, E2, E3 and EC (the source's own code for the fifth tier is "EC", not "E4") across as many seasons as are available, saved to a local data directory with checksums so results stay reproducible. Done when: the same archive can be rebuilt from scratch by one command.
- [x] `P1-02` **Load into DuckDB** — Typed schema, one row per match, with division and season as first-class columns. Done when: every archived CSV loads without type coercion warnings.
- [x] `P1-03` **Column availability audit** — Map exactly which seasons carry shots, shots on target, corners, cards and referee, and which carry closing odds columns. Older seasons are missing several of these. Done when: a coverage table shows what is usable for which period.
- [x] `P1-04` **Club name canonicalisation** — Team names vary across sources and seasons. Build a mapping to canonical club IDs, with a manual override table, handling promotion and relegation between divisions. Done when: a club can be tracked continuously across divisions and decades.
- [x] `P1-05` **Optional: Fjelstul historical depth** — Import the Fjelstul English Football Database for long-run history and full EFL coverage back to 1888, useful for team-strength priors. Note the CC BY-SA 4.0 share-alike licence before building on it. Done when: it is either integrated or explicitly ruled out, with the reason recorded.
- [x] `P1-06` **Data quality report** — Nulls, impossible values, duplicate fixtures, wrong match counts per season, and season boundary errors. Done when: every anomaly is either fixed or documented as known.

### Baseline Model {labels: phase-1, modelling}

- [x] `P1-07` **Walk-forward harness** — As-of-date evaluation where every parameter is fitted only on matches played before the fixture being predicted. Include a deliberate leakage test that must fail loudly. Done when: shuffling the date column breaks the backtest.
- [x] `P1-08` **Poisson attack and defence strengths** — Fit per-team scoring and conceding rates plus home advantage, with exponential time decay on match age. Done when: coefficients are stable and sensible across seasons.
- [x] `P1-09` **Dixon-Coles correction** — Adjust the dependency between low scorelines, where a plain Poisson model is known to be wrong. Done when: fitted 0-0, 1-0, 0-1 and 1-1 frequencies match observed frequencies.
- [x] `P1-10` **Derive market probabilities** — Convert the score grid into 1X2 and over/under 2.5 probabilities, matching the markets the CSVs carry odds for. Done when: derived probabilities are internally consistent.
- [x] `P1-11` **Promoted and relegated team handling** — Newly promoted clubs have no history in their new division. Decide and implement how their strength is initialised, since getting this wrong distorts every August. Done when: promoted-team predictions are no worse than league average in their first ten matches.

### Benchmarking Against the Market {labels: phase-1, evaluation}

- [x] `P1-12` **De-vig the closing odds** — Strip bookmaker margin from closing prices to get the market's implied true probability. Prefer Pinnacle where available, as the sharpest benchmark; fall back to the market average column. Done when: de-vigged probabilities sum to 1 and are stored alongside each match.
- [x] `P1-13` **Accuracy metrics** — Log-loss, Brier score and calibration curves for the model and for the closing odds, computed on identical matches. Done when: the two are directly comparable on one chart.
- [x] `P1-14` **Simulated betting backtest** — Apply an edge threshold, size with flat stakes and with fractional Kelly, settle against results, and report returns and maximum drawdown. Bookmakers take no commission, so returns are gross of nothing. Done when: results are reproducible from the archive alone.
- [x] `P1-15` **Line movement analysis** — The CSVs carry both opening and closing odds. Check whether prices moved toward your selections between the two, as a proxy for closing line value. Done when: movement is reported separately from profit.
- [x] `P1-16` **Sensitivity analysis** — Does any result hold across divisions, across seasons, and across edge thresholds, or does it depend on one league in one period? Done when: the answer is a table, not an anecdote.
- [x] `P1-17` **Overfitting controls** — Hold out the most recent seasons entirely and touch them once. Count how many tuning decisions were made against the development set. Done when: the held-out result is reported separately and honestly.
- [x] `P1-18` **Phase 1 gate report** — Does the baseline beat closing odds anywhere, and by how much? Done when: the report states plainly whether it does not, which is the most likely outcome and is still a useful finding. **Verdict: no, not anywhere** — see `docs/reports/phase1_gate_report.md`.

---

## Phase 2 — Shot-Based Simulation Model {milestone: Phase 2 — Shot-Based Simulation}

> Open data has no event coordinates, so the zone-transition Markov model is not buildable.
> Shots and shots on target are available, and support a meaningfully richer model than Poisson.

### Model {labels: phase-2, module-2, modelling}

- [ ] `P2-01` **Shot generation rates** — Per-team rates of shots created and conceded, time-decayed and shrunk toward the division mean by sample size. Done when: out-of-sample shot predictions beat a naive league-average model.
- [ ] `P2-02` **Shot quality proxy** — Without xG, estimate shot quality from the shots-on-target ratio and conversion rate, shrunk heavily since conversion is noisy. Done when: implied goals reconcile with actual goals per team per season.
- [ ] `P2-03` **Contextual features** — Home advantage, rest days, and referee tendencies where the data supports them. Done when: each feature can be switched off individually.
- [ ] `P2-04` **Feature ablation framework** — Measure what each feature contributes to out-of-sample accuracy, so nothing survives on intuition alone. Done when: features that add nothing are removed.

### Simulation {labels: phase-2, module-3, simulation}

- [ ] `P2-05` **Monte Carlo simulator in NumPy** — Simulate each match as shots generated, converted to shots on target, converted to goals, across many iterations. Done when: simulated score distributions match observed distributions on historical data.
- [ ] `P2-06` **Analytic correctness tests** — Degenerate inputs with known answers to pin the simulator's behaviour. Done when: all cases match within Monte Carlo error.
- [ ] `P2-07` **Derive all markets** — 1X2, over/under lines, both teams to score and correct score from the simulated distribution. Done when: derived markets are consistent with each other.
- [ ] `P2-08` **Standard error reporting** — Attach a Monte Carlo error to every probability and flag any market too noisy to act on. Done when: exotic markets are automatically flagged as low confidence.
- [ ] `P2-09` **CPU throughput benchmark** — Measure how long 100,000 iterations actually take on this simpler model. Done when: the timing is recorded and the GPU decision is made on evidence.
- [ ] `P2-10` **Optional CuPy port** — Only if CPU throughput turns out to be a real constraint. A shot-based model has a small state space and may not need a GPU at all. Done when: either ported and benchmarked, or explicitly deferred with the reason recorded.

### Validation {labels: phase-2, evaluation}

- [ ] `P2-11` **Walk-forward backtest against the Poisson baseline** — Same harness, same matches, same metrics. Done when: the comparison is like for like.
- [ ] `P2-12` **Benchmark against closing odds** — Log-loss and Brier score versus the de-vigged market, on the held-out seasons. Done when: the gap to the market is quantified.
- [ ] `P2-13` **Calibration by market type** — Where is the model well calibrated and where is it not? Done when: reliability curves exist per market.
- [ ] `P2-14` **Simulated betting backtest with realistic constraints** — Apply an edge threshold, realistic stake limits, and only prices that were actually quoted. Done when: returns and drawdown are reported on held-out data only.
- [ ] `P2-15` **Division comparison** — Run the same evaluation on the Premier League, Championship, League One and League Two separately. Lower divisions attract less bookmaker attention and may be where any edge lives. Done when: results are broken out per division.
- [ ] `P2-16` **Phase 2 gate report and go/no-go** — Does the model beat closing odds on held-out data in any division? Done when: the decision to build the live pipeline in Phase 3 rests on this answer, and stopping here is treated as an acceptable outcome.

---

## Phase 3 — Odds Comparison & Value Detection {milestone: Phase 3 — Odds & Value Detection}

> Do not start this phase unless the Phase 2 gate (P2-16) passed. Everything here costs money
> or time and is only worth building on top of a model that beat closing prices offline.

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
