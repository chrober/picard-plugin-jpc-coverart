"""Pure helpers for exact GTIN-based JPC image lookup."""

import re


IMAGE_WIDTHS = (600, 1200, 2400)
DEFAULT_IMAGE_WIDTH = 2400
WIDTH_OPTION = "image_width"


def normalize_width(value):
    """Use a supported width, or restore the default for invalid settings."""
    return (
        value if type(value) is int and value in IMAGE_WIDTHS else DEFAULT_IMAGE_WIDTH
    )


def normalize_barcode(value):
    """Validate EAN-13 or UPC-A and preserve/pad leading zeroes."""
    if not isinstance(value, str):
        return None
    barcode = value.strip()
    if not re.fullmatch(r"[0-9]{12,13}", barcode):
        return None
    if not any(digit != "0" for digit in barcode):
        return None
    total = sum(
        int(digit) * (1 if index % 2 == 0 else 3)
        for index, digit in enumerate(reversed(barcode))
    )
    if total % 10:
        return None
    return barcode.zfill(13)


def cover_url(value, width=DEFAULT_IMAGE_WIDTH):
    """Build a candidate URL using JPC's observed w{width}/front/0 pattern."""
    barcode = normalize_barcode(value)
    if barcode is None:
        return None
    return (
        f"https://media1.jpc.de/image/w{normalize_width(width)}/front/0/{barcode}.jpg"
    )


def cover_urls(value, width=DEFAULT_IMAGE_WIDTH):
    """Return candidate URLs from the requested width down to the smallest."""
    barcode = normalize_barcode(value)
    if barcode is None:
        return []
    maximum = normalize_width(width)
    return [
        cover_url(barcode, size) for size in reversed(IMAGE_WIDTHS) if size <= maximum
    ]
