-- De-vigged closing-price probabilities per match (P1-12), stored
-- alongside the match rather than recomputed each time it's needed for
-- accuracy metrics (P1-13), the betting backtest (P1-14), or line
-- movement analysis (P1-15). `source` records which raw odds columns
-- were used, since Pinnacle and the market-average column have
-- different historical coverage (see column_coverage.md) and mixing
-- them silently would make the benchmark inconsistent across eras.
CREATE TABLE devigged_closing_odds (
    match_id      TEXT NOT NULL PRIMARY KEY REFERENCES matches (match_id),
    source        TEXT NOT NULL,  -- 'pinnacle' | 'market_average'
    prob_home     DOUBLE NOT NULL,
    prob_draw     DOUBLE NOT NULL,
    prob_away     DOUBLE NOT NULL
);
