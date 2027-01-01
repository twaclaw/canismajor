"""
Installs the 3D model of the International Space Station in the Stellarium user folder,
and a detailed map of the Earth, which is seen behind it.
Stellarium must be closed. Running it again updates the installed version.

Usage: uv run scripts/install_iss_model.py [--user-dir DIR] [--uninstall]
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

SOURCE = Path(__file__).parent.parent / "models" / "iss"
MODEL_FILES = ["iss.obj.gz", "iss.mtl", "iss.jpg"]
# The name is the one that Stellarium looks for, the format doesn't have to match it
EARTH_MAP = SOURCE.parent / "earth" / "earth-clouds.jpg"
EARTH_TEXTURE = "earth-clouds.png"
USER_DIRS = [
    Path.home() / "Library/Application Support/Stellarium",
    Path.home() / ".stellarium",
]


def remove_sections(text: str) -> str:
    """Removes the sections [iss_*] and the comments that come with them"""
    parts = re.split(r"(?m)^(?=\[)", text)
    text = "".join(p for p in parts if not re.match(r"\[iss_(model|camera)\]", p))
    return text.rstrip("\n") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-dir", type=Path, help="Stellarium user data directory")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()

    user_dir = args.user_dir or next((d for d in USER_DIRS if d.exists()), None)
    ini = user_dir / "data" / "ssystem_minor.ini" if user_dir else None
    if not ini or not ini.exists():
        sys.exit(
            "ssystem_minor.ini not found in the Stellarium user folder. Start Stellarium "
            "once with the Solar System Editor plugin enabled, or use --user-dir"
        )

    backup = ini.with_name("ssystem_minor.ini.before_iss")
    if not backup.exists():
        shutil.copy2(ini, backup)

    text = remove_sections(ini.read_text(encoding="utf-8"))
    models = user_dir / "models"
    texture = user_dir / "textures" / EARTH_TEXTURE
    if args.uninstall:
        for name in MODEL_FILES:
            (models / name).unlink(missing_ok=True)
        texture.unlink(missing_ok=True)
    else:
        sections = (SOURCE / "ssystem.ini").read_text(encoding="utf-8")
        text += "\n" + sections[sections.index("[iss_model]") :]
        models.mkdir(exist_ok=True)
        for name in MODEL_FILES:
            shutil.copy2(SOURCE / name, models / name)
        texture.parent.mkdir(exist_ok=True)
        shutil.copy2(EARTH_MAP, texture)
    ini.write_text(text, encoding="utf-8")
    print(f"{'Removed from' if args.uninstall else 'Installed in'} {user_dir}")


if __name__ == "__main__":
    main()
