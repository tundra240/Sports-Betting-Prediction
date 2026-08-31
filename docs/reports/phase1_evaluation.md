# Phase 1 evaluation: walk-forward Poisson/Dixon-Coles vs closing odds

Development: 30551 matches (1213-2324). Holdout: 5176 matches (2024-25, 2025-26), evaluated once.

### Development: accuracy (P1-13)

n = 30551 matches

| Metric | Model | Closing odds | Model beats market? |
|---|---|---|---|
| Log-loss (lower is better) | 1.0416 | 1.0231 | no |
| Brier score (lower is better) | 0.6255 | 0.6136 | no |

Reliability curve, home-win probability, model vs market (5 bins):

| Bin | Model: mean pred / observed | Market: mean pred / observed |
|---|---|---|
| 0.0-0.2 | 0.15 / 0.19 | 0.15 / 0.16 |
| 0.2-0.4 | 0.32 / 0.34 | 0.32 / 0.32 |
| 0.4-0.6 | 0.48 / 0.47 | 0.48 / 0.48 |
| 0.6-0.8 | 0.67 / 0.65 | 0.67 / 0.69 |
| 0.8-1.0 | 0.85 / 0.83 | 0.84 / 0.86 |

### Development: betting backtest (P1-14) and threshold sensitivity (P1-16)

| Edge threshold | Bets | Flat-stake ROI | Flat max drawdown | Kelly final bankroll | Kelly max drawdown |
|---|---|---|---|---|---|
| 0% | 29084 | -4.79% | 1409.64 units | 0.00 | 104.36 |
| 2% | 26840 | -4.79% | 1317.48 units | 0.00 | 104.36 |
| 5% | 22863 | -4.98% | 1215.48 units | 0.00 | 104.36 |

### Development: division breakdown at 2% edge threshold (P1-16)

| Division | Bets | Flat-stake ROI | Model log-loss | Market log-loss |
|---|---|---|---|---|
| E0 | 4098 | -3.48% | 0.9664 | 0.9495 |
| E1 | 5951 | -3.45% | 1.0514 | 1.0359 |
| E2 | 5670 | -5.63% | 1.0450 | 1.0300 |
| E3 | 5607 | -5.77% | 1.0687 | 1.0517 |
| EC | 5514 | -5.33% | 1.0543 | 1.0263 |

### Development: line movement (P1-15, Pinnacle-sourced bets only)

Of 26724 flagged bets (edge >= 2%) with a Pinnacle open price available, the closing price moved toward the selection in 8755 (32.8%) — reported separately from profit, as a closing-line-value proxy ahead of real exchange-based CLV in Phase 3.

### Holdout (2024-25 & 2025-26): accuracy (P1-13)

n = 5176 matches

| Metric | Model | Closing odds | Model beats market? |
|---|---|---|---|
| Log-loss (lower is better) | 1.0396 | 1.0177 | no |
| Brier score (lower is better) | 0.6234 | 0.6105 | no |

Reliability curve, home-win probability, model vs market (5 bins):

| Bin | Model: mean pred / observed | Market: mean pred / observed |
|---|---|---|
| 0.0-0.2 | 0.15 / 0.19 | 0.16 / 0.11 |
| 0.2-0.4 | 0.32 / 0.33 | 0.32 / 0.31 |
| 0.4-0.6 | 0.48 / 0.47 | 0.49 / 0.50 |
| 0.6-0.8 | 0.66 / 0.66 | 0.67 / 0.67 |
| 0.8-1.0 | 0.85 / 0.85 | 0.84 / 0.96 |

### Holdout (2024-25 & 2025-26): betting backtest (P1-14) and threshold sensitivity (P1-16)

| Edge threshold | Bets | Flat-stake ROI | Flat max drawdown | Kelly final bankroll | Kelly max drawdown |
|---|---|---|---|---|---|
| 0% | 3245 | -8.94% | 313.83 units | 0.08 | 112.30 |
| 2% | 2935 | -8.17% | 270.31 units | 0.08 | 112.39 |
| 5% | 2467 | -9.27% | 255.26 units | 0.11 | 111.18 |

### Holdout (2024-25 & 2025-26): division breakdown at 2% edge threshold (P1-16)

| Division | Bets | Flat-stake ROI | Model log-loss | Market log-loss |
|---|---|---|---|---|
| E0 | 508 | -6.43% | 1.0106 | 0.9901 |
| E1 | 684 | -7.32% | 1.0479 | 1.0335 |
| E2 | 558 | -3.62% | 1.0308 | 1.0120 |
| E3 | 599 | -5.95% | 1.0580 | 1.0399 |
| EC | 586 | -17.25% | 1.0415 | 1.0045 |

### Holdout (2024-25 & 2025-26): line movement (P1-15, Pinnacle-sourced bets only)

Of 2916 flagged bets (edge >= 2%) with a Pinnacle open price available, the closing price moved toward the selection in 751 (25.8%) — reported separately from profit, as a closing-line-value proxy ahead of real exchange-based CLV in Phase 3.
