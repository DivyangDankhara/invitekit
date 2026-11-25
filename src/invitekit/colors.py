"""Colour parsing: hex codes, rgb(...) and a few common names -> "#RRGGBB"."""

from __future__ import annotations

import re

NAMED_COLORS = {
    "black": "#000000",
    "white": "#FFFFFF",
    "red": "#FF0000",
    "darkred": "#8B0000",
    "crimson": "#DC143C",
    "maroon": "#800000",
    "pink": "#FFC0CB",
    "orange": "#FFA500",
    "gold": "#FFD700",
    "yellow": "#FFFF00",
    "olive": "#808000",
    "lime": "#00FF00",
    "green": "#008000",
    "darkgreen": "#006400",
    "teal": "#008080",
    "cyan": "#00FFFF",
    "blue": "#0000FF",
    "navy": "#000080",
    "purple": "#800080",
    "magenta": "#FF00FF",
    "brown": "#A52A2A",
    "gray": "#808080",
    "grey": "#808080",
    "silver": "#C0C0C0",
}

_HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", re.IGNORECASE)


def parse_color(value: object) -> str:
    """Return ``value`` as an upper-case ``#RRGGBB`` string, or raise ValueError."""
    text = str(value).strip()
    named = NAMED_COLORS.get(text.lower())
    if named:
        return named
    m = _HEX.match(text)
    if m:
        digits = m.group(1)
        if len(digits) == 3:
            digits = "".join(c * 2 for c in digits)
        return "#" + digits.upper()
    m = _RGB.match(text)
    if m:
        parts = [int(p) for p in m.groups()]
        if all(0 <= p <= 255 for p in parts):
            return "#" + "".join(f"{p:02X}" for p in parts)
    raise ValueError(
        f"'{value}' is not a colour. Use a hex code in quotes like \"#FF0000\", "
        f"rgb(255, 0, 0), or a name such as red, green, blue, maroon, gold, black"
    )


def to_rgb(color: str) -> tuple[float, float, float]:
    """``"#RRGGBB"`` -> (r, g, b) floats in 0..1, as PyMuPDF drawing calls expect."""
    h = parse_color(color).lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255)
