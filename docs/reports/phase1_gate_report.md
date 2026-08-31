# Phase 1 gate report (P1-18)

## Verdict: no — the baseline does not beat closing odds, anywhere

The walk-forward Dixon-Coles-adjusted Poisson model does not beat de-vigged
closing prices on held-out data. Not overall, not in any single division,
not at any edge threshold, in development or in holdout. This is the
outcome the roadmap explicitly flagged as most likely, and it is a useful,
actionable finding, not a failed experiment — full detail in
[`phase1_evaluation.md`](phase1_evaluation.md).

## Headline numbers

| | Development (2012-13 to 2023-24, 30,551 matches) | Holdout (2024-25 & 2025-26, 5,176 matches, touched once) |
|---|---|---|
| Model log-loss | 1.0416 | 1.0396 |
| Market log-loss | 1.0231 | 1.0177 |
| Model Brier | 0.6255 | 0.6234 |
| Market Brier | 0.6136 | 0.6105 |
| Flat-stake ROI @ 2% edge | -4.79% | -8.17% |
| Kelly (0.25x) bankroll from 100, @ 2% edge | ~0.00 | 0.08 |

The market beats the model on every metric, in both periods, by a
consistent margin — the log-loss gap is 0.0185 in development and 0.0219
in holdout, not a collapse from one period to the other. Betting the
model's edge loses money at every threshold tested (0%, 2%, 5%) in both
periods, in all five divisions. Kelly staking is the most dramatic
result: it doesn't just underperform, it comes close to wiping out the
simulated bankroll in both periods — the expected consequence of sizing
aggressively against a systematically wrong edge estimate, not a bug.

## Line movement (P1-15) reinforces the same conclusion

Of the bets flagged at a 2% edge threshold, the closing Pinnacle price
moved *toward* the model's selection only 32.8% of the time in
development and 25.8% in holdout. A model with genuine edge would expect
this figure to run comfortably *above* 50% — the market tends to move
toward real information as it arrives. Seeing it well below 50% in both
periods suggests the model's disagreements with the market are, if
anything, anti-correlated with where the market subsequently moves —
consistent with "no edge" rather than "edge not yet detected."

## Overfitting controls (P1-17)

**Holdout discipline.** 2024-25 and 2025-26 (5,176 matches) were set
aside as holdout before any real-data run of this pipeline happened, and
were evaluated exactly once — the run that produced this report and
`phase1_evaluation.md`. No hyperparameter, threshold, or design decision
below was revisited after seeing holdout numbers.

**Every tuning decision, and what it was based on:**

| Decision | Value | Basis |
|---|---|---|
| Time-decay half-life | 180 days | Domain reasoning (~6 months of recent form); tried once, not swept against development accuracy |
| Refit cadence | Weekly | Computational tractability (a full-archive walk-forward needs ~560 refits either way; daily would need ~2,600) — not chosen for accuracy |
| Kelly fraction | 0.25x | The roadmap's own stated convention (0.25-0.50x), not tuned |
| Edge thresholds tested | 0%, 2%, 5% | A standard sensitivity sweep decided before running, not chosen after seeing which one looked best |
| Weight cutoff | 1e-4 | Numerical/performance parameter (drops matches decayed to negligible weight), not accuracy-tuned |
| Model family (Dixon-Coles Poisson), features (attack/defence/home-adv/division-base) | — | Fixed by the roadmap's specification (P1-08/P1-09) before this pipeline was ever run against real data |

No parameter here was grid-searched or iteratively adjusted against
development log-loss or ROI — every value above was fixed once, on
reasoning or convention, before the first real-data run. That's a
stronger overfitting guard than the development/holdout split alone: even
development's numbers weren't used to pick anything.

**Consistency check.** Development and holdout tell the same story on
every axis (model log-loss/Brier worse than market; every division
loses money; Kelly is punished hardest) — there's no sign the model
looked better on development and fell apart on data it hadn't seen. It
looks equally uninformative in both.

## What this means for the roadmap

This is exactly what Part 6 of the roadmap calls the likely and
legitimate outcome: EPL-and-below closing prices are efficient, and a
low-information analytical baseline (team-level attack/defence rates
plus home advantage) isn't expected to beat them. The Phase 1 gate
doesn't block Phase 2 — Phase 2 uses a genuinely richer signal
(shots and shot quality, not just goals) and is worth attempting on its
own terms. What Phase 1 *does* establish is the bar Phase 2 has to clear
(`P2-16`): Phase 2's own log-loss has to beat both this Poisson baseline
*and* closing odds on held-out data before Phase 3 (which costs money)
is worth starting at all.
