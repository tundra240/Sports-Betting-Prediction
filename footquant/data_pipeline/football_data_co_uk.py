"""Archiver for football-data.co.uk's match CSVs (P1-01).

Covers divisions E0 (Premier League), E1 (Championship), E2 (League One),
E3 (League Two), and EC (National League) — note the source calls the
fifth tier "EC", not "E4". A division/season combination that doesn't
exist (e.g. EC before it started publishing) returns an HTTP 300 with an
HTML "could not be found" page rather than a clean 404; that's treated
as "not available" and skipped, not as an error.

Every fetch is checksummed and recorded in a manifest so the archive is
provably reproducible: rerunning without --force re-verifies content
against the manifest and only rewrites files that actually changed.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

BASE_URL = "https://www.football-data.co.uk/mmz4281"

# Earliest season each division has published data for, keyed by the
# season's start year. Confirmed against the source's own index page.
DIVISION_START_YEAR: dict[str, int] = {
    "E0": 1993,
    "E1": 2000,
    "E2": 2000,
    "E3": 2000,
    "EC": 2005,
}

DIVISION_NAMES: dict[str, str] = {
    "E0": "Premier League",
    "E1": "Championship",
    "E2": "League One",
    "E3": "League Two",
    "EC": "National League",
}

_REQUEST_DELAY_SECONDS = 0.2  # courtesy delay between requests to a small site


def season_code(start_year: int) -> str:
    end_year = start_year + 1
    return f"{start_year % 100:02d}{end_year % 100:02d}"


def season_start_year(season: str) -> int:
    """Inverts season_code(): "9394" -> 1993, "2324" -> 2023. Every season
    this project generates comes from season_code() in the first place, so
    the same pivot (yy >= 50 -> 19yy, else 20yy) inverts it exactly rather
    than needing to guess.
    """
    yy = int(season[:2])
    return 1900 + yy if yy >= 50 else 2000 + yy


def current_season_start_year(today: date) -> int:
    # The English season runs roughly August-May; treat July as the
    # cutover so a summer archive run already picks up the new season.
    return today.year if today.month >= 7 else today.year - 1


def seasons_for_division(division: str, today: date) -> list[int]:
    start = DIVISION_START_YEAR[division]
    end = current_season_start_year(today)
    return list(range(start, end + 1))


def csv_url(division: str, season: str) -> str:
    return f"{BASE_URL}/{season}/{division}.csv"


@dataclass(frozen=True)
class ArchivedFile:
    division: str
    season: str
    path: Path
    sha256: str
    size_bytes: int
    fetched_at: datetime
    changed: bool  # False if content was unchanged from a prior run


def _load_manifest(manifest_path: Path) -> dict[str, dict[str, str]]:
    if not manifest_path.exists():
        return {}
    return json.loads(manifest_path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _save_manifest(manifest_path: Path, manifest: dict[str, dict[str, str]]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")


@retry(
    retry=retry_if_exception_type(httpx.TransportError),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    stop=stop_after_attempt(4),
)
def _get(client: httpx.Client, url: str) -> httpx.Response:
    return client.get(url)


def _is_available(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "")
    return response.status_code == 200 and "text/csv" in content_type


def archive_division_season(
    client: httpx.Client,
    data_dir: Path,
    division: str,
    season: str,
    manifest: dict[str, dict[str, str]],
    *,
    force: bool = False,
) -> ArchivedFile | None:
    """Fetch one division/season CSV. Returns None if that combination
    isn't published by the source (not an error — just not available).
    """
    response = _get(client, csv_url(division, season))
    if not _is_available(response):
        return None

    content = response.content
    checksum = hashlib.sha256(content).hexdigest()
    key = f"{division}/{season}"
    dest = data_dir / "raw" / division / f"{season}.csv"
    previously_recorded = manifest.get(key, {}).get("sha256")
    changed = force or previously_recorded != checksum or not dest.exists()

    if changed:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)

    fetched_at = datetime.now(UTC)
    manifest[key] = {
        "sha256": checksum,
        "size_bytes": str(len(content)),
        "fetched_at": fetched_at.isoformat(),
    }
    return ArchivedFile(
        division=division,
        season=season,
        path=dest,
        sha256=checksum,
        size_bytes=len(content),
        fetched_at=fetched_at,
        changed=changed,
    )


def archive_all(
    client: httpx.Client,
    data_dir: Path,
    divisions: tuple[str, ...] = tuple(DIVISION_START_YEAR),
    today: date | None = None,
    *,
    force: bool = False,
    delay_seconds: float = _REQUEST_DELAY_SECONDS,
) -> list[ArchivedFile]:
    resolved_today = today or datetime.now(UTC).date()
    manifest_path = data_dir / "manifest.json"
    manifest = _load_manifest(manifest_path)

    archived: list[ArchivedFile] = []
    for division in divisions:
        for start_year in seasons_for_division(division, resolved_today):
            season = season_code(start_year)
            result = archive_division_season(
                client, data_dir, division, season, manifest, force=force
            )
            if result is not None:
                archived.append(result)
            if delay_seconds:
                time.sleep(delay_seconds)

    _save_manifest(manifest_path, manifest)
    return archived


def manifest_summary(archived: list[ArchivedFile]) -> dict[str, object]:
    return {
        "total_files": len(archived),
        "changed_files": sum(1 for a in archived if a.changed),
        "total_bytes": sum(a.size_bytes for a in archived),
        "by_division": sorted({a.division for a in archived}),
        "files": [
            {
                "division": a.division,
                "season": a.season,
                "path": str(a.path),
                "sha256": a.sha256,
                "size_bytes": a.size_bytes,
                "fetched_at": a.fetched_at.isoformat(),
                "changed": a.changed,
            }
            for a in archived
        ],
    }
