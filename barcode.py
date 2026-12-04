"""Pure helpers for exact GTIN-based JPC image lookup."""

import re


def normalize_barcode(value):
    """Validate EAN-13 or UPC-A and preserve/pad leading zeroes."""
    if not isinstance(value, str):
        return None
    barcode = value.strip()
    if not re.fullmatch(r"[0-9]{12,13}", barcode):
        return None
    if not any(digit != "0" for digit in barcode):
        return None
    total = sum(int(digit) * (1 if index % 2 == 0 else 3)
                for index, digit in enumerate(reversed(barcode)))
    if total % 10:
        return None
    return barcode.zfill(13)


def cover_url(value):
    """Build a candidate URL using JPC's observed w2400/front/0 pattern."""
    barcode = normalize_barcode(value)
    if barcode is None:
        return None
    return f"https://media1.jpc.de/image/w2400/front/0/{barcode}.jpg"
