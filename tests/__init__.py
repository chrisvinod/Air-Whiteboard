import logging
import os
import tempfile

logging.disable(logging.CRITICAL)

os.environ["AIR_WHITEBOARD_SETTINGS"] = os.path.join(
    tempfile.gettempdir(), "air-whiteboard-tests", "does-not-exist.json"
)
os.environ["AIR_WHITEBOARD_LOGS"] = os.path.join(
    tempfile.gettempdir(), "air-whiteboard-tests", "logs"
)
os.environ["QT_LOGGING_RULES"] = "default.warning=false"
