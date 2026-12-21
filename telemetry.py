# telemetry.py

import logging

from config import get_settings


def configure_logging() -> None:
    """
    Configure application-wide logging.

    Call this once during application startup. ``force=True`` replaces
    handlers installed earlier (e.g. by a server or test runner), which
    would otherwise make ``basicConfig`` a silent no-op.
    """

    settings = get_settings()

    logging.basicConfig(
        level=settings.log_level,
        format=(
            "%(asctime)s "
            "%(levelname)s "
            "%(name)s "
            "%(message)s"
        ),
        force=True,
    )


def get_logger(name: str) -> logging.Logger:
    """
    Return a logger associated with the specified module.
    """

    return logging.getLogger(name)
