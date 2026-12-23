# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""
Prepares the picture of an exoplanet for the tour: a square crop in several sizes, because
Stellarium does not smooth the images it scales, and the credit line.

Usage: uv run scripts/exoplanet_picture.py photo.jpg kepler_22_b --credit "NASA/JPL-Caltech"
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUTPUT = Path(__file__).parent.parent / "img" / "exoplanets"
# The same list is in templates/_exoplanets.ssc
SIZES = [200, 240, 290, 340, 400, 480, 570, 680, 810, 960]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("name", help="value of 'picture' in the configuration file")
    parser.add_argument("--credit", required=True, help="text below the picture")
    parser.add_argument("--x", type=float, default=0.5, help="center, 0 (left) to 1")
    parser.add_argument("--y", type=float, default=0.5, help="center, 0 (top) to 1")
    parser.add_argument("--side", type=float, default=1, help="fraction of the height")
    args = parser.parse_args()

    image = Image.open(args.image).convert("RGB")
    side = int(min(args.side * image.height, image.width))
    left = min(max(int(args.x * image.width - side / 2), 0), image.width - side)
    top = min(max(int(args.y * image.height - side / 2), 0), image.height - side)
    image = image.crop((left, top, left + side, top + side))

    OUTPUT.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        copy = image.resize((size, size), Image.Resampling.LANCZOS)
        copy.save(OUTPUT / f"{args.name}_{size}.jpg", quality=88)

    font = ImageFont.load_default(11)
    label = Image.new("RGB", (int(font.getlength(args.credit)) + 4, 17))
    ImageDraw.Draw(label).text((2, 1), args.credit, font=font, fill=(150, 150, 150))
    label.save(OUTPUT / f"{args.name}_credit.png")


if __name__ == "__main__":
    main()
