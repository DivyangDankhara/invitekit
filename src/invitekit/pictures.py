"""Each guest's card as pictures (JPG), one per page.

A picture shows right in a WhatsApp chat, where a PDF shows as a file to open; it is also handy
for other apps (a status, a story, an email body). The pictures are always made from the guest's
finished PDF, so a picture never says anything its PDF does not.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

FOLDER = "pictures"  # next to the PDFs
LONG_SIDE = 2048  # pixels on the long side: sharp on a phone, and the size WhatsApp keeps
QUALITY = 88  # JPG quality


def picture_names(pdf: Path, pages: int) -> list[str]:
    """``Asha.jpg`` for a one-page card; ``Asha (page 1).jpg``, ``Asha (page 2).jpg``… for more."""
    stem = Path(pdf).stem
    return [f"{stem}.jpg"] if pages == 1 else [f"{stem} (page {i}).jpg" for i in range(1, pages + 1)]


def card_pictures(pdf: str | Path, *, long_side: int = LONG_SIDE, quality: int = QUALITY) -> list[tuple[str, bytes]]:
    """The pages of a made card as JPG pictures: ``[(file name, bytes), …]``."""
    pdf = Path(pdf)
    out = []
    with pymupdf.open(pdf) as doc:
        names = picture_names(pdf, doc.page_count)
        for page, name in zip(doc, names):
            zoom = long_side / max(page.rect.width, page.rect.height)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            out.append((name, pix.tobytes("jpg", jpg_quality=quality)))
    return out


def write_pictures(pdf: str | Path, folder: str | Path) -> list[Path]:
    """Save the card's pictures into ``folder`` and return them. Pictures already there and newer
    than the PDF are kept as they are."""
    pdf, folder = Path(pdf), Path(folder)
    with pymupdf.open(pdf) as doc:
        targets = [folder / n for n in picture_names(pdf, doc.page_count)]
    made = pdf.stat().st_mtime
    if all(t.is_file() and t.stat().st_mtime >= made for t in targets):
        return targets
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in card_pictures(pdf):
        (folder / name).write_bytes(data)
    return targets
