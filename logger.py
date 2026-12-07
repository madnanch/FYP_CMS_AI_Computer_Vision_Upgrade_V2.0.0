# FILE: logger.py
"""
Structured rotating file logger for offline production diagnostics.
Writes to logs/app.log without disturbing the Tkinter UI.
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from config import LOG_DIR

_CONFIGURED = False


def setup_logging(log_dir=LOG_DIR, level=logging.INFO):
    global _CONFIGURED
    if _CONFIGURED:
        return logging.getLogger("cms")
    try:
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "app.log")
        handler = RotatingFileHandler(log_path, maxBytes=1024 * 1024, backupCount=5, encoding="utf-8")
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        root = logging.getLogger("cms")
        root.setLevel(level)
        root.addHandler(handler)
        root.propagate = False
        _CONFIGURED = True
    except Exception:
        # Never block app startup if log folder is read-only
        pass
    return logging.getLogger("cms")


def get_logger(name="cms"):
    if not _CONFIGURED:
        setup_logging()
    return logging.getLogger("cms." + name if not name.startswith("cms") else name)


def install_exception_hook():
    """Logs uncaught exceptions to logs/app.log before delegating to default hook."""
    log = get_logger("crash")
    orig_hook = sys.excepthook

    def _hook(exc_type, exc_value, exc_tb):
        log.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))
        orig_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook
