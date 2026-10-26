"""Structured, trace-aware logging system with automatic secret redaction."""

import logging
import re
import sys
from contextvars import ContextVar

from backend.core.config import get_settings

# ContextVar for tracing user interactions end-to-end
current_trace_id: ContextVar[str] = ContextVar("current_trace_id", default="system")

# Sensitive patterns to redact automatically from logs: (regex, replacement)
SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?i)(api[_-]?key|secret|token|password|bearer\s+)[:=]\s*([^\s,;]+)"),
        r"\1: [REDACTED]",
    ),
    (re.compile(r"sk-[a-zA-Z0-9_-]{20,}"), "[REDACTED_KEY]"),
    (re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b"), "[REDACTED_CARD]"),
]


class RedactingFormatter(logging.Formatter):
    """Log formatter that automatically masks secrets and attaches trace IDs."""

    def format(self, record: logging.LogRecord) -> str:
        # Attach trace ID if not explicitly present
        if not hasattr(record, "trace_id"):
            record.trace_id = current_trace_id.get()

        message = super().format(record)
        for pattern, replacement in SENSITIVE_PATTERNS:
            message = pattern.sub(replacement, message)
        return message


def setup_logging(level: str = "INFO") -> None:
    """Initialize root and application loggers with structured formatting."""
    log_format = "%(asctime)s | %(levelname)-7s | [%(trace_id)s] | %(name)s : %(message)s"
    formatter = RedactingFormatter(log_format, datefmt="%Y-%m-%d %H:%M:%S")

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Remove existing handlers to prevent duplicates
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    log_dir = get_settings().paths.logs_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_dir / "jarvis.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """Obtain a logger configured for the application."""
    return logging.getLogger(name)
