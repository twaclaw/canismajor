"""
Installs the bodies for the script of the asteroid that killed the dinosaurs in the
Stellarium user folder: the asteroid, the Earth 66 million years ago and the cameras.
Stellarium must be closed. Running it again updates the installed version.

Usage: uv run scripts/install_dinosaurs_model.py [--user-dir DIR] [--uninstall]
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

SOURCE = Path(__file__).parent.parent / "models" / "dinosaurs"
MODEL_FILES = ["dino_asteroid.obj.gz", "dino_asteroid.mtl"]
USER_DIRS = [
    Path.home() / "Library/Application Support/Stellarium",
    Path.home() / ".stellarium",
]


def remove_sections(text: str) -> str:
    """Removes the sections [dino_*]"""
    parts = re.split(r"(?m)^(?=\[)", text)
    text = "".join(p for p in parts if not p.startswith("[dino_"))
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

    backup = ini.with_name("ssystem_minor.ini.before_dinosaurs")
    if not backup.exists():
        shutil.copy2(ini, backup)

    # Stellarium looks for the texture of a 3D model next to it, and for the maps in textures
    files = [(SOURCE / name, user_dir / "models" / name) for name in MODEL_FILES]
    files.append((SOURCE / "dino_asteroid.jpg", user_dir / "models" / "dino_asteroid.jpg"))
    for path in sorted(SOURCE.glob("dino_earth_*.jpg")):
        files.append((path, user_dir / "textures" / path.name))

    text = remove_sections(ini.read_text(encoding="utf-8"))
    if args.uninstall:
        for _, target in files:
            target.unlink(missing_ok=True)
    else:
        sections = (SOURCE / "ssystem.ini").read_text(encoding="utf-8")
        text += "\n" + sections[sections.index("[dino_") :]
        for source, target in files:
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(source, target)
    ini.write_text(text, encoding="utf-8")
    print(f"{'Removed from' if args.uninstall else 'Installed in'} {user_dir}")


if __name__ == "__main__":
    main()
