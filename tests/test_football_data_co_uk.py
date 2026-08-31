from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from footquant.data_pipeline.football_data_co_uk import (
    archive_all,
    archive_division_season,
    csv_url,
    current_season_start_year,
    season_code,
    seasons_for_division,
)

SAMPLE_CSV = b"Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR\nE0,11/08/23,Arsenal,Forest,2,1,H\n"
NOT_FOUND_HTML = b"<html><body>Multiple Choices</body></html>"


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


def test_season_code_formats_normally() -> None:
    assert season_code(1993) == "9394"
    assert season_code(2023) == "2324"


def test_season_code_wraps_at_year_boundary() -> None:
    assert season_code(1999) == "9900"


def test_current_season_start_year_before_july() -> None:
    assert current_season_start_year(date(2026, 3, 1)) == 2025


def test_current_season_start_year_from_july() -> None:
    assert current_season_start_year(date(2026, 7, 1)) == 2026


def test_seasons_for_division_respects_start_year() -> None:
    seasons = seasons_for_division("EC", date(2007, 1, 1))
    assert seasons == [2005, 2006]


def test_csv_url_shape() -> None:
    assert csv_url("E0", "2324") == "https://www.football-data.co.uk/mmz4281/2324/E0.csv"


def test_archive_division_season_writes_file_and_records_manifest(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=SAMPLE_CSV, headers={"content-type": "text/csv"})

    manifest: dict[str, dict[str, str]] = {}
    with _client(httpx.MockTransport(handler)) as client:
        result = archive_division_season(client, tmp_path, "E0", "2324", manifest)

    assert result is not None
    assert result.changed is True
    assert result.path.read_bytes() == SAMPLE_CSV
    assert manifest["E0/2324"]["sha256"] == result.sha256


def test_archive_division_season_skips_unavailable_combination(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(300, content=NOT_FOUND_HTML, headers={"content-type": "text/html"})

    manifest: dict[str, dict[str, str]] = {}
    with _client(httpx.MockTransport(handler)) as client:
        result = archive_division_season(client, tmp_path, "EC", "9394", manifest)

    assert result is None
    assert not (tmp_path / "raw" / "EC" / "9394.csv").exists()


def test_archive_division_season_is_idempotent_on_unchanged_content(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=SAMPLE_CSV, headers={"content-type": "text/csv"})

    manifest: dict[str, dict[str, str]] = {}
    with _client(httpx.MockTransport(handler)) as client:
        first = archive_division_season(client, tmp_path, "E0", "2324", manifest)
        second = archive_division_season(client, tmp_path, "E0", "2324", manifest)

    assert first is not None
    assert second is not None
    assert first.changed is True
    assert second.changed is False


def test_archive_all_builds_a_manifest_across_divisions(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/EC/" in request.url.path or request.url.path.endswith("EC.csv"):
            return httpx.Response(
                300, content=NOT_FOUND_HTML, headers={"content-type": "text/html"}
            )
        return httpx.Response(200, content=SAMPLE_CSV, headers={"content-type": "text/csv"})

    with _client(httpx.MockTransport(handler)) as client:
        archived = archive_all(
            client,
            tmp_path,
            divisions=("E0", "EC"),
            today=date(2006, 1, 1),
            delay_seconds=0.0,
        )

    # E0 exists back to 1993; EC always 404s in this fake handler.
    assert all(a.division == "E0" for a in archived)
    assert len(archived) == len(seasons_for_division("E0", date(2006, 1, 1)))

    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert all(key.startswith("E0/") for key in manifest)


@pytest.mark.parametrize("division", ["E0", "E1", "E2", "E3", "EC"])
def test_seasons_for_division_never_empty_by_today(division: str) -> None:
    assert len(seasons_for_division(division, date(2026, 8, 31))) > 0
