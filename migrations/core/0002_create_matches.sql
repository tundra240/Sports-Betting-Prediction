-- One row per match from the football-data.co.uk archive (P1-02).
-- Team names are the source's own raw strings, not canonical club IDs —
-- see club_alias (0003) for the canonicalisation layer. Stats and odds
-- columns are nullable because coverage genuinely varies by era; see the
-- column-coverage report (P1-03) for exactly what's usable when.
CREATE TABLE matches (
    match_id                     TEXT PRIMARY KEY,
    division                     TEXT NOT NULL,
    season                       TEXT NOT NULL,
    match_date                   DATE NOT NULL,
    kickoff_time                 TEXT,
    home_team                    TEXT NOT NULL,
    away_team                    TEXT NOT NULL,
    home_goals                   INTEGER NOT NULL,
    away_goals                   INTEGER NOT NULL,
    result                       TEXT NOT NULL,
    ht_home_goals                INTEGER,
    ht_away_goals                INTEGER,
    ht_result                    TEXT,
    referee                      TEXT,
    home_shots                   INTEGER,
    away_shots                   INTEGER,
    home_shots_on_target         INTEGER,
    away_shots_on_target         INTEGER,
    home_fouls                   INTEGER,
    away_fouls                   INTEGER,
    home_corners                 INTEGER,
    away_corners                 INTEGER,
    home_yellow                  INTEGER,
    away_yellow                  INTEGER,
    home_red                     INTEGER,
    away_red                     INTEGER,
    -- Individual bookmakers with the longest historical coverage.
    bet365_home                  DOUBLE,
    bet365_draw                  DOUBLE,
    bet365_away                  DOUBLE,
    william_hill_home            DOUBLE,
    william_hill_draw            DOUBLE,
    william_hill_away            DOUBLE,
    -- Pinnacle: sharpest single book, but only published from ~2012-13.
    pinnacle_open_home           DOUBLE,
    pinnacle_open_draw           DOUBLE,
    pinnacle_open_away           DOUBLE,
    pinnacle_close_home          DOUBLE,
    pinnacle_close_draw          DOUBLE,
    pinnacle_close_away          DOUBLE,
    -- Market-average closing price, only published from 2019-20 onward
    -- under this column naming (AvgCH/AvgCD/AvgCA, AvgC>2.5/AvgC<2.5).
    market_avg_close_home        DOUBLE,
    market_avg_close_draw        DOUBLE,
    market_avg_close_away        DOUBLE,
    market_avg_close_over_2_5    DOUBLE,
    market_avg_close_under_2_5   DOUBLE,
    -- The predecessor "Betbrain average" columns (BbAvH/BbAvD/BbAvA,
    -- BbAv>2.5/BbAv<2.5), roughly 2009-10 through 2018-19. Not a clean
    -- opening/closing split like the columns above — kept separate
    -- rather than merged, so downstream code knows which it's using.
    legacy_market_avg_home       DOUBLE,
    legacy_market_avg_draw       DOUBLE,
    legacy_market_avg_away       DOUBLE,
    legacy_market_avg_over_2_5   DOUBLE,
    legacy_market_avg_under_2_5  DOUBLE,
    source_file                  TEXT NOT NULL
);

CREATE INDEX idx_matches_division_season ON matches (division, season);
CREATE INDEX idx_matches_date ON matches (match_date);
