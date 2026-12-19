"""Font files: finding them, embedding them, and checking they cover the text."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pymupdf

from .errors import FontError

BUNDLED_FONTS_DIR = Path(__file__).with_name("fonts")
FONT_SUFFIXES = {".ttf", ".otf", ".ttc"}


def bundled_fonts() -> list[str]:
    """File names of the fonts shipped with InviteKit (usable by name in any project)."""
    return sorted(p.name for p in BUNDLED_FONTS_DIR.iterdir() if p.suffix.lower() in FONT_SUFFIXES)


def find_font_file(spec: str, root: Path) -> Path:
    """Absolute path -> as is; otherwise next to the project, then in the bundled fonts."""
    p = Path(spec).expanduser()
    candidates = [p] if p.is_absolute() else [root / p, BUNDLED_FONTS_DIR / p]
    for c in candidates:
        if c.is_file():
            return c
    tried = ", ".join(str(c) for c in candidates)
    raise FontError(f"font file '{spec}' not found (looked in: {tried})")


# Bold and italic come from their own font files, found next to the font by name:
# MyFont-Regular.ttf -> MyFont-Bold.ttf, MyFont-Italic.ttf, MyFont-BoldItalic.ttf
# (a SemiBold file stands in for a missing Bold one).
_PLAIN = re.compile(r"[-_ ]?(Regular|Variable|Book|Roman|Normal)$", re.I)
_FACES = {
    "bold": ("Bold", "SemiBold", "Semibold"),
    "italic": ("Italic",),
    "bold_italic": ("BoldItalic", "Bold Italic", "SemiBoldItalic", "SemiboldItalic"),
}


def font_faces(path: Path) -> dict[str, Path]:
    """The bold, italic and bold italic files of the font at ``path``, those that exist."""
    path = Path(path)
    base = _PLAIN.sub("", path.stem)
    found: dict[str, Path] = {}
    if base == path.stem and re.search(r"(Bold|Italic|Light|Medium|Black)$", base, re.I):
        return found  # a font that is itself bold, italic or light has no faces of its own
    for face, names in _FACES.items():
        for name in names:
            for sep in ("-", "_", "", " "):
                for suffix in (path.suffix, path.suffix.lower(), ".ttf", ".otf"):
                    candidate = path.with_name(f"{base}{sep}{name}{suffix}")
                    if candidate.is_file() and candidate != path:
                        found[face] = candidate
                        break
                if face in found:
                    break
            if face in found:
                break
    return found


class FontSet:
    """The project's fonts, ready for the HTML text engine.

    Each font gets a neutral internal family name, so user-chosen names with spaces,
    quotes or any script cannot break the generated CSS.
    """

    def __init__(self, fonts: dict[str, str], root: Path):
        self.archive = pymupdf.Archive()
        self._family: dict[str, str] = {}
        self._glyphs: dict[str, pymupdf.Font] = {}
        self.paths: dict[str, Path] = {}
        self.faces: dict[str, dict[str, Path]] = {}  # font name -> its bold / italic / bold_italic files
        css: list[str] = []
        for i, (name, spec) in enumerate(fonts.items(), start=1):
            path = find_font_file(spec, root)
            data = path.read_bytes()
            try:
                self._glyphs[name] = pymupdf.Font(fontbuffer=data)
            except Exception as e:
                raise FontError(f"font '{name}': could not read {path.name} as a font ({e})") from None
            family = f"ikfont{i}"
            entry = f"{family}{path.suffix.lower()}"
            self.archive.add((data, entry))
            css.append(f"@font-face {{font-family:{family}; src:url({entry});}}")
            self._family[name] = family
            self.paths[name] = path
            self.faces[name] = font_faces(path)
            for face, face_path in self.faces[name].items():
                face_entry = f"{family}-{face}{face_path.suffix.lower()}"
                self.archive.add((face_path.read_bytes(), face_entry))
                weight = "bold" if face in ("bold", "bold_italic") else "normal"
                style = "italic" if face in ("italic", "bold_italic") else "normal"
                css.append(f"@font-face {{font-family:{family}; font-weight:{weight}; font-style:{style}; src:url({face_entry});}}")
        self.css = "\n".join(css)

    def has_face(self, name: str | None, bold: bool, italic: bool) -> bool:
        """Whether the chosen font can print bold and/or italic (it has the file for it)."""
        if name is None or not (bold or italic):
            return True
        face = "bold_italic" if bold and italic else "bold" if bold else "italic"
        return face in self.faces.get(name, {})

    def family(self, name: str | None) -> str | None:
        return self._family[name] if name is not None else None

    def missing_chars(self, name: str | None, text: str) -> list[str]:
        """Characters in ``text`` the font has no glyph for (spaces/invisible marks ignored)."""
        if name is None:
            return []
        font = self._glyphs[name]
        missing: list[str] = []
        for ch in text:
            if ch in missing or ch.isspace() or unicodedata.category(ch) in ("Cf", "Cc", "Zs"):
                continue
            if not font.has_glyph(ord(ch)):
                missing.append(ch)
        return missing
