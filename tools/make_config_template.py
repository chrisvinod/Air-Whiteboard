import dataclasses
import json
from pathlib import Path

from air_whiteboard.config.settings import Settings

TEMPLATE = Path(__file__).resolve().parents[1] / "config.template.json"


def template_text() -> str:
    content = {
        "_help": [
            "This is an overview. Air Whiteboard doesn't read this file.",
            "Copy single values from here into the overrides of your own settings file:",
            "%APPDATA%\\AirWhiteboard\\settings.json",
            "What each value means is explained in README.md, under All settings.",
        ],
        "overrides": dataclasses.asdict(Settings()),
    }
    return json.dumps(content, indent=2) + "\n"


if __name__ == "__main__":
    TEMPLATE.write_text(template_text(), encoding="utf-8")
    print(f"Written: {TEMPLATE}")
