import argparse
from html import escape

import qrcode
from qrcode.image.svg import SvgPathImage as Factory
from yaml import safe_load


def create_qr_code(
    data: str, box_size: int = 10, border: int = 4, save_to: str | None = None
) -> tuple[bytes, int]:
    """
    The version parameter is an integer from 1 to 40 that controls the size of the QR Code (the smallest, version 1, is a 21x21 matrix). Set to None and use the fit parameter when making the code to determine this automatically.
    """
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white", image_factory=Factory)
    size = (qr.modules_count + 2 * border) * box_size
    if save_to:
        img.save(save_to)
    return img.to_string(), size


def create_qr_grid(
    data_list: list[str],
    grid_size: tuple[int, int],
    qr_size: int = 100,
    spacing: int = 10,
    output_file: str = "output.svg",
    max_size: int | None = None,
):
    cols, rows = grid_size

    svg_header = f'<svg xmlns="http://www.w3.org/2000/svg" width="{cols * (qr_size + spacing)}" height="{rows * (qr_size + spacing)}">'
    svg_footer = "</svg>"
    svg_content = [svg_header]

    max_size_ = 0
    qrcodes = []
    sizes = []

    for d in data_list:
        qr_svg, size = create_qr_code(d, box_size=4, border=0)
        qrcodes.append(qr_svg)
        sizes.append(size)
        max_size_ = max(max_size_, size)

    if max_size is None:
        max_size = max_size_

    scaling_factors = [max_size / size for size in sizes]

    for i, data in enumerate(qrcodes):
        row = i // cols
        col = i % cols

        x = col * (qr_size + spacing)
        y = row * (qr_size + spacing)

        scale = scaling_factors[i]
        qr_svg = data

        qr_svg_transformed = (
            f'<g transform="translate({x},{y}) scale({scale})">{qr_svg}</g>'
        )
        svg_content.append(qr_svg_transformed)

    svg_content.append(svg_footer)
    with open(output_file, "w") as f:
        f.write("\n".join(svg_content))


def create_qr_page(
    codes: list[tuple[str, str]],
    cols: int = 5,
    qr_size: float = 20,
    output_file: str = "output.svg",
):
    """
    Spaces the QR codes uniformly in the upper half of an A4 page in portrait orientation.
    codes has the text to encode and the label below the code; the sizes are in mm.
    """
    width, height = 210, 297
    margin = 10
    label_height = 4.2
    rows = -(-len(codes) // cols)
    column = (width - 2 * margin) / cols
    free = height / 2 - 2 * margin - rows * (qr_size + label_height)
    row_gap = free / (rows - 1) if rows > 1 else 0
    if column < qr_size or row_gap < 0:
        raise ValueError(f"{len(codes)} codes of {qr_size} mm don't fit in half a page")

    content = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{height}mm" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
    ]
    for i, (data, label) in enumerate(codes):
        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=1, border=0
        )
        qr.add_data(data)
        qr.make(fit=True)
        center = margin + (i % cols + 0.5) * column
        top = margin + (i // cols) * (qr_size + label_height + row_gap)
        path = "".join(
            f"M{x},{y}h1v1h-1z"
            for y, line in enumerate(qr.get_matrix())
            for x, dark in enumerate(line)
            if dark
        )
        content.append(
            f'<path transform="translate({center - qr_size / 2:.3f},{top:.3f}) scale({qr_size / qr.modules_count:.5f})" d="{path}"/>'
        )
        content.append(
            f'<text x="{center:.3f}" y="{top + qr_size + label_height:.3f}" font-family="Helvetica, Arial, sans-serif" font-size="2.8" text-anchor="middle">{escape(label)}</text>'
        )
    content.append("</svg>")
    with open(output_file, "w") as f:
        f.write("\n".join(content))


def main():
    parser = argparse.ArgumentParser(
        description="Generate QR codes based on a list of objects in a yaml file"
    )

    parser.add_argument(
        "--output", type=str, help="Output file name", default="output.svg"
    )

    subparser = parser.add_subparsers(dest="command")

    # Single QR Code
    single_parser = subparser.add_parser(
        "single", help="Generate a single QR code of the given data"
    )
    single_parser.add_argument(
        "--data", type=str, help="Data to encode in the QR code", required=True
    )
    single_parser.add_argument(
        "--size", type=int, help="Size of the QR code", default=200
    )

    const_parser = subparser.add_parser(
        "constellations", help="Generate QR codes for 88 constellations"
    )
    const_parser.add_argument(
        "--size",
        type=int,
        help="Size of each QR code in the grid. If not specified, the size of the largest QR Code is used",
        default=None,
    )

    objects_parser = subparser.add_parser(
        "objects",
        help="Generate a grid of QR codes for objects and scripts in the configuration file",
    )

    objects_parser.add_argument(
        "--conf", type=str, help="YAML configuration file", required=True
    )

    objects_parser.add_argument(
        "--what",
        type=str,
        help="What to generate [O]bjects, [S]cripts",
        default="OS",
    )

    page_parser = subparser.add_parser(
        "page",
        help="Generate an A4 page with labeled QR codes in its upper half",
    )
    page_parser.add_argument(
        "codes", nargs="+", help='Codes as data=label, e.g. "iss=Space Station"'
    )

    args = parser.parse_args()

    if args.command == "constellations":
        from stellarium import constellations

        data = list(constellations.keys())
        grid_size = (8, 11)
        create_qr_grid(
            data,
            grid_size,
            qr_size=90,
            spacing=10,
            max_size=args.size,
            output_file=args.output,
        )

    elif args.command == "objects":
        with open(args.conf, "r") as file:
            conf = safe_load(file)
            data = []
            if "O" in args.what:
                # The exoplanets are only shown by their tour, they don't have a code
                exoplanets = conf["scripts"].get("exoplanets", {}).get("args", {})
                data.extend(
                    k
                    for k in conf["search"]["objects"]
                    if k not in exoplanets.get("_PLANETS", {})
                )
            if "S" in args.what:
                direct_scripts = [
                    k
                    for k in conf["scripts"].keys()
                    if k not in ["constellation", "object"]
                    # The planets have the same code for the object and the script
                    and k not in [d.lower() for d in data]
                ]
                data.extend(direct_scripts)

        grid_size = (8, 11)
        create_qr_grid(
            data,
            grid_size,
            qr_size=90,
            spacing=10,
            max_size=200,
            output_file=args.output,
        )

    elif args.command == "page":
        codes = [code.partition("=") for code in args.codes]
        create_qr_page(
            [(data, label or data) for data, _, label in codes],
            output_file=args.output,
        )

    elif args.command == "single":
        if args.data:
            data = args.data
        else:
            parser.print_help()
            return

        qr_svg, size = create_qr_code(data, box_size=4, border=0, save_to=args.output)


if __name__ == "__main__":
    main()
