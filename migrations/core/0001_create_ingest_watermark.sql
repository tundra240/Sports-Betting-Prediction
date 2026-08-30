-- Tracks each ingestion provider's resume point so a killed worker can
-- pick up where it left off instead of re-fetching from scratch.
CREATE TABLE ingest_watermark (
    provider    TEXT NOT NULL PRIMARY KEY,
    last_cursor TEXT,
    updated_at  TIMESTAMP NOT NULL DEFAULT current_timestamp
);
