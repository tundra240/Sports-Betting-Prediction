-- Maps a raw team name, as it appears in matches.home_team/away_team, to
-- a stable canonical club ID -- so a club stays trackable across
-- divisions (promotion/relegation) and any renaming or naming drift in
-- the source data (see footquant/data_pipeline/clubs.py).
CREATE TABLE club_alias (
    raw_name    TEXT PRIMARY KEY,
    club_id     TEXT NOT NULL
);

CREATE INDEX idx_club_alias_club_id ON club_alias (club_id);
