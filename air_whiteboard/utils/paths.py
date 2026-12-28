import sys
from pathlib import Path

MODEL_FILENAME = "hand_landmarker.task"


def asset_path(name: str) -> Path:
    bundle_folder = getattr(sys, "_MEIPASS", None)
    root = Path(bundle_folder) if bundle_folder else Path(__file__).resolve().parents[2]
    return root / "assets" / name
