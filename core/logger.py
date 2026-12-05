"""Structured rotating file logging for ULTRON runtime and security audits."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _build_rotating_handler(log_file: Path, level: int) -> RotatingFileHandler:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_file,
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    return handler


def setup_logging(logs_dir: Path, level: str = "INFO") -> logging.Logger:
    """Configure the main `ultron` rotating file logger without stdout noise."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger = logging.getLogger("ultron")
    logger.setLevel(numeric_level)
    logger.propagate = False

    target_path = (logs_dir / "ultron.log").resolve()
    for existing in list(logger.handlers):
        if isinstance(existing, RotatingFileHandler) and Path(existing.baseFilename).resolve() == target_path:
            existing.setLevel(numeric_level)
            return logger

    logger.addHandler(_build_rotating_handler(target_path, numeric_level))
    return logger


def get_audit_logger(logs_dir: Path) -> logging.Logger:
    """Configure and return the dedicated security audit file logger."""
    logger = logging.getLogger("ultron.security_audit")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    target_path = (logs_dir / "security_audit.log").resolve()
    for existing in list(logger.handlers):
        if isinstance(existing, RotatingFileHandler) and Path(existing.baseFilename).resolve() == target_path:
            return logger

    logger.addHandler(_build_rotating_handler(target_path, logging.INFO))
    return logger
