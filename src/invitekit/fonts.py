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


# The built-in fonts have only regular letters for most scripts. For these, InviteKit brings a bold
# font of the same design, used for that script's letters in a bold box (in its own folder, so it is
# not offered as a font to choose): (script, its letters, the bold file).
SCRIPT_BOLD_DIR = BUNDLED_FONTS_DIR / "script-bold"
SCRIPT_BOLD = [
    ("gujarati", "\u0A80-\u0AFF", "NotoSerifGujarati-Bold.ttf"),
]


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
        # bold letters for scripts the built-in fonts have only in regular (see SCRIPT_BOLD)
        self._script_bold: list[tuple[re.Pattern, str, int]] = []
        for k, (script, letters, file) in enumerate(SCRIPT_BOLD, start=1):
            path = SCRIPT_BOLD_DIR / file
            if not path.is_file():
                continue
            family, entry = f"ikbold{k}", f"ikbold{k}{path.suffix.lower()}"
            self.archive.add((path.read_bytes(), entry))
            css.append(f"@font-face {{font-family:{family}; font-weight:bold; src:url({entry});}}")
            # a run of the script's letters, with the joiners and dandas written inside its words
            run = re.compile(f"[{letters}\u200c\u200d\u0964\u0965]+")
            self._script_bold.append((run, family, ord(letters[0]) + 5))  # its 5th letter, to test a font with
        self.css = "\n".join(css)

    def has_face(self, name: str | None, bold: bool, italic: bool) -> bool:
        """Whether the chosen font can print bold and/or italic (it has the file for it)."""
        if name is None or not (bold or italic):
            return True
        face = "bold_italic" if bold and italic else "bold" if bold else "italic"
        return face in self.faces.get(name, {})

    def bold_scripts(self, markup: str, font: str | None) -> str:
        """In a bold box, put the letters of the scripts in SCRIPT_BOLD in their bold font, unless the
        box's own font has those letters (then its own bold is used, or the check says it has none).
        ``markup`` is the box's text, already escaped for HTML."""
        for run, family, sample in self._script_bold:
            if font is not None and self._glyphs[font].has_glyph(sample):
                continue
            markup = run.sub(lambda m: f'<span style="font-family:{family}">{m.group(0)}</span>', markup)
        return markup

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
