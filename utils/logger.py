"""Central logging setup: console + rotating log file."""

import logging
import sys
from logging.handlers import RotatingFileHandler

from config.settings import get_settings

_ROOT_NAME = "yla"
_configured = False


def _configure() -> None:
    global _configured
    if _configured:
        return
    settings = get_settings()
    root = logging.getLogger(_ROOT_NAME)
    root.setLevel(settings.log_level.upper())
    root.propagate = False
    formatter = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            settings.log_dir / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError as exc:  # read-only filesystem etc.
        root.warning("File logging disabled: %s", exc)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger (``yla.<name>``)."""
    _configure()
    return logging.getLogger(f"{_ROOT_NAME}.{name}")
