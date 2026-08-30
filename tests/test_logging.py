import json

import pytest

from footquant.logging import configure_logging, get_logger, run_context


@pytest.fixture(autouse=True)
def _configure() -> None:
    configure_logging()


def test_run_id_is_present_on_every_log_line_in_a_run(capsys: pytest.CaptureFixture[str]) -> None:
    logger = get_logger("sim_engine")

    with run_context() as run_id:
        logger.info("sim.started", fixture_id="EPL-2026-001")
        logger.info("sim.finished", fixture_id="EPL-2026-001", n_sims=100_000)

    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 2
    records = [json.loads(line) for line in lines]
    assert all(record["run_id"] == run_id for record in records)
    assert [record["event"] for record in records] == ["sim.started", "sim.finished"]


def test_different_runs_get_different_run_ids(capsys: pytest.CaptureFixture[str]) -> None:
    logger = get_logger("data_pipeline")

    with run_context() as run_id_a:
        logger.info("ingest.started")
    with run_context() as run_id_b:
        logger.info("ingest.started")

    assert run_id_a != run_id_b


def test_log_lines_outside_a_run_context_have_no_run_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    logger = get_logger("market_engine")

    logger.info("book.updated")

    record = json.loads(capsys.readouterr().out.strip())
    assert "run_id" not in record
