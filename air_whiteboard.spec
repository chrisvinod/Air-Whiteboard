import shutil
from importlib.metadata import version
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

PROJECT = Path(SPECPATH)
MODEL = PROJECT / "assets" / "hand_landmarker.task"

if not MODEL.is_file():
    raise SystemExit(f"The hand model is missing: {MODEL}\nREADME.md says where to get it.")
if version("mediapipe") != "0.10.33":
    raise SystemExit("Wrong MediaPipe version. From 0.10.35 on it sends usage metrics to Google.\n"
                     "Install the versions from requirements.txt.")

analysis = Analysis(
    ["main.py"],
    pathex=[str(PROJECT)],
    binaries=collect_dynamic_libs("mediapipe"),
    datas=[(str(MODEL), "assets"), *collect_data_files("mediapipe")],
    excludes=["matplotlib", "sounddevice", "tkinter"],
    runtime_hooks=[str(PROJECT / "build_files" / "leave_out_matplotlib.py")],
)

exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="AirWhiteboard",
    console=False,
    upx=False,
)

COLLECT(exe, analysis.binaries, analysis.datas, name="AirWhiteboard", upx=False)

for name in ("README.md", "config.template.json"):
    shutil.copy(PROJECT / name, Path(DISTPATH) / "AirWhiteboard" / name)
