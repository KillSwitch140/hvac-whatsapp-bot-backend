"""Simple logging setup helpers."""

import logging


_IS_CONFIGURED = False


def configure_logging(level: str = "INFO") -> None:
    """Configure process-wide logging once."""
    global _IS_CONFIGURED
    if _IS_CONFIGURED:
        return

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    _IS_CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Get a logger with basic configuration applied."""
    configure_logging()
    return logging.getLogger(name)
