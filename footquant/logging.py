"""Structured JSON logging. Every log line carries a `run_id` bound via
contextvars, so a single simulation/ingest/execution run can be
reconstructed end-to-end just by filtering the log stream on that id.
"""

from __future__ import annotations

import logging
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import structlog
from structlog.typing import FilteringBoundLogger


def new_run_id() -> str:
    return uuid.uuid4().hex


def configure_logging(level: str = "INFO") -> None:
    log_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=log_level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


@contextmanager
def run_context(run_id: str | None = None) -> Iterator[str]:
    """Bind a run_id into every log call made within this block, across
    every module that calls get_logger() — the correlation is what makes
    a run reconstructable from logs alone.
    """
    resolved_run_id = run_id or new_run_id()
    structlog.contextvars.bind_contextvars(run_id=resolved_run_id)
    try:
        yield resolved_run_id
    finally:
        structlog.contextvars.unbind_contextvars("run_id")


def get_logger(*args: object, **kwargs: object) -> FilteringBoundLogger:
    logger: FilteringBoundLogger = structlog.get_logger(*args, **kwargs)
    return logger
