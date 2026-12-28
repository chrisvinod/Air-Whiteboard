import faulthandler
import logging
import os
import sys
import threading
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path

FOLDER_VARIABLE = "AIR_WHITEBOARD_LOGS"
MAX_BYTES = 1_000_000
OLD_FILES = 3

log = logging.getLogger(__name__)
_crash_file = None


def log_folder() -> Path:
    chosen = os.environ.get(FOLDER_VARIABLE)
    if chosen:
        return Path(chosen)
    base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else None
    return Path(base or Path.home() / ".local" / "state") / "AirWhiteboard" / "logs"


def set_up_logging() -> Path | None:
    global _crash_file
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    layout = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(console)
    path = log_folder() / "air-whiteboard.log"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            path, maxBytes=MAX_BYTES, backupCount=OLD_FILES, encoding="utf-8"
        )
        _crash_file = open(path.parent / "crash.log", "w", encoding="utf-8")
        faulthandler.enable(_crash_file)
    except OSError as error:
        log.warning("No log file can be written: %s", error)
        return None
    handler.setFormatter(layout)
    root.addHandler(handler)
    return path


def catch_unexpected_errors(tell_user: Callable[[str], None]) -> None:
    def handle(kind, error, traceback) -> None:
        if issubclass(kind, KeyboardInterrupt):
            sys.__excepthook__(kind, error, traceback)
            return
        log.critical("Unexpected error", exc_info=(kind, error, traceback))
        tell_user(f"Unexpected error: {error}. Details are in the log file.")

    sys.excepthook = handle
    threading.excepthook = lambda args: handle(args.exc_type, args.exc_value, args.exc_traceback)
