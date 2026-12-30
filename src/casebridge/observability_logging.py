"""Structured JSON logging configuration (split from observability)."""

import logging
import os
import sys
from typing import Any

import structlog

from . import entries

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
ENV_LOG_LEVEL = "CASEBRIDGE_LOG_LEVEL"


def resolve_log_level(explicit: entries.OptText = None) -> str:
    """CLI flag wins, then the environment, then WARNING.

    Unknown values fall back to WARNING rather than crashing a clinic
    workstation over a typo in an environment variable; the health
    command reports the level actually in effect.
    """
    candidate = (explicit or os.environ.get(ENV_LOG_LEVEL) or "WARNING").strip().upper()
    return candidate if candidate in LOG_LEVELS else "WARNING"


def configure_logging(level: entries.OptText = None) -> structlog.stdlib.BoundLogger:
    """Configure structlog JSON logging to stderr (idempotent)."""
    resolved = resolve_log_level(level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="ts"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, resolved)),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=False,
    )
    logger: structlog.stdlib.BoundLogger = structlog.get_logger("casebridge")
    return logger


def log_event(logger: structlog.stdlib.BoundLogger, level: int, event: str, **fields: Any) -> None:
    method = {
        logging.DEBUG: logger.debug,
        logging.INFO: logger.info,
        logging.WARNING: logger.warning,
        logging.ERROR: logger.error,
        logging.CRITICAL: logger.critical,
    }.get(level, logger.info)
    method(event, **fields)
