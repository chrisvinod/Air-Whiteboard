import json
import logging
import math
import os
import sys
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

from air_whiteboard.config.settings import GestureSettings, Settings

log = logging.getLogger(__name__)

PATH_VARIABLE = "AIR_WHITEBOARD_SETTINGS"

SECTIONS = tuple(field.name for field in fields(Settings))

_RANGES: dict[str, tuple[float, float]] = {
    "index": (0, 20), "max_index": (0, 20), "width": (160, 1920), "height": (120, 1080),
    "fps": (5, 120), "center_x": (0.2, 0.8), "center_y": (0.2, 0.8), "palm_center_y": (0.2, 0.9),
    "region_width": (0.2, 1.0), "region_max_height": (0.2, 1.0), "aspect": (0.3, 5.0),
    "ink_smoothing": (0.0, 5.0), "ink_delay_s": (0.0, 2.0),
    "ink_delay_after_switch_s": (0.0, 2.0), "drawing_release_s": (0.0, 0.5),
    "keep_tolerance": (1.0, 1.5), "eraser_radius": (5.0, 300.0), "max_undo_operations": (1, 5000),
    "detection_confidence": (0.1, 0.95), "presence_confidence": (0.1, 0.95),
    "tracking_confidence": (0.1, 0.95), "min_handedness_score": (0.5, 0.99),
    "extended_reach": (0.3, 0.9), "folded_reach": (0.1, 0.6),
    "retreat_suspected": (0.5, 0.99), "retreat_certain": (0.4, 0.98),
    "both_palms_hold_s": (0.3, 5.0),
}

_ORDER = (
    ("folded_reach", "extended_reach"), ("drawing_min_reach", "extended_reach"),
    ("erasing_min_reach", "extended_reach"), ("thumb_folded", "thumb_out"),
    ("thumb_fist", "thumb_out"), ("fingers_joined", "fingers_loose"),
    ("fingers_loose", "fingers_separated"), ("drawing_turn_start", "drawing_turn_stop"),
    ("retreat_certain", "retreat_suspected"), ("undo_max_movement", "undo_cancel_distance"),
)

_SHORTER_THAN_CLEAR = ("drawing_hold_s", "colour_hold_s", "eraser_hold_s", "undo_hold_s")
CLEAR_MARGIN_S = 0.10

_HELP = [
    "Restart Air Whiteboard after changing this file.",
    "overrides: single values that replace the usual ones. All names and usual values are in",
    "config.template.json, next to README.md.",
]


@dataclass(frozen=True)
class LoadedSettings:
    settings: Settings
    problems: tuple[str, ...] = ()


def settings_path() -> Path:
    chosen = os.environ.get(PATH_VARIABLE)
    if chosen:
        return Path(chosen)
    base = os.environ.get("APPDATA") if sys.platform == "win32" else None
    return Path(base or Path.home() / ".config") / "AirWhiteboard" / "settings.json"


def load_settings(path: Path | None = None, create: bool = False) -> LoadedSettings:
    path = path or settings_path()
    try:
        content = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        if create:
            write_settings_file(path)
        return LoadedSettings(Settings())
    except (OSError, ValueError) as error:
        return _report(LoadedSettings(
            Settings(),
            (f"The settings file can't be read, so the usual settings are used: {error}",),
        ))
    return _report(interpret(content))


def _report(loaded: LoadedSettings) -> LoadedSettings:
    for problem in loaded.problems:
        log.warning("Settings: %s", problem)
    return loaded


def write_settings_file(path: Path) -> None:
    content = {"_help": _HELP, "overrides": {section: {} for section in SECTIONS}}
    temporary = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
    except OSError:
        log.exception("The settings file could not be created: %s", path)


def interpret(content: Any) -> LoadedSettings:
    problems: list[str] = []
    if not isinstance(content, dict):
        return LoadedSettings(Settings(), ("The settings file must contain { ... }.",))
    for name in content:
        if name not in ("_help", "profile", "overrides"):
            problems.append(f'"{name}" is not known.')

    base = Settings()
    overrides = content.get("overrides", {})
    if not isinstance(overrides, dict):
        problems.append('"overrides" must contain { ... }.')
        overrides = {}
    sections = {}
    for section, values in overrides.items():
        if section not in SECTIONS:
            problems.append(f'"{section}" is not known. Use {", ".join(SECTIONS)}.')
        elif not isinstance(values, dict):
            problems.append(f'"{section}" must contain {{ ... }}.')
        else:
            sections[section] = _apply(getattr(base, section), section, values, problems)
    settings = replace(base, **sections)
    settings = replace(
        settings, gestures=_make_consistent(settings.gestures, base.gestures, problems)
    )
    return LoadedSettings(settings, tuple(problems))


def _apply(base: Any, section: str, values: dict, problems: list[str]) -> Any:
    accepted = {}
    known = {field.name for field in fields(base)}
    for name, value in values.items():
        label = f"{section}.{name}"
        if name not in known:
            problems.append(f"{label} is not known.")
            continue
        usual = getattr(base, name)
        if isinstance(usual, str):
            if value in ("Left", "Right"):
                accepted[name] = value
            else:
                problems.append(f'{label} must be "Left" or "Right".')
            continue
        if value is None and name == "aspect":
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            problems.append(f"{label} must be a number.")
            continue
        low, high = _range_of(name, usual)
        if not low <= value <= high:
            problems.append(f"{label} must be between {low:g} and {high:g}, not {value:g}.")
        elif isinstance(usual, int) and value != int(value):
            problems.append(f"{label} must be a whole number.")
        else:
            accepted[name] = int(value) if isinstance(usual, int) else float(value)
    return replace(base, **accepted)


def _range_of(name: str, usual: float) -> tuple[float, float]:
    if name in _RANGES:
        return _RANGES[name]
    if name.endswith("_deg") or "_turn_" in name or name.endswith("_tilt"):
        return 5.0, 85.0
    return usual / 10, usual * 10


def _make_consistent(
    gestures: GestureSettings, base: GestureSettings, problems: list[str]
) -> GestureSettings:
    for smaller, larger in _ORDER:
        if getattr(gestures, smaller) >= getattr(gestures, larger):
            problems.append(f"gestures.{smaller} must be smaller than gestures.{larger}. "
                            "The usual values are used for both.")
            gestures = replace(gestures, **{
                smaller: getattr(base, smaller), larger: getattr(base, larger)
            })
    if any(getattr(gestures, a) >= getattr(gestures, b) for a, b in _ORDER):
        gestures = base

    needed = max(getattr(gestures, name) for name in _SHORTER_THAN_CLEAR) + CLEAR_MARGIN_S
    if gestures.both_palms_hold_s < needed - 1e-9:
        problems.append("gestures.both_palms_hold_s was raised to "
                        f"{needed:.2f}, because Clear All must take longer than every other gesture.")
        gestures = replace(gestures, both_palms_hold_s=needed)
    return gestures
