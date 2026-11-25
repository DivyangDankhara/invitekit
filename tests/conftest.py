"""Shared helpers: tiny generated templates, data files and project files."""

from __future__ import annotations

import csv
import os
import textwrap
from pathlib import Path

import pymupdf
import pytest

from invitekit import Engine, load_project

REPO = Path(__file__).resolve().parents[1]

# The editors started by the tests never ask GitHub for a newer version (tests/test_updates.py
# turns the check back on with a stand-in for GitHub).
os.environ["INVITEKIT_UPDATE_CHECK"] = "off"


def make_template(path: Path, pages: int = 2, width: float = 400, height: float = 300) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=width, height=height)
        page.draw_rect(pymupdf.Rect(5, 5, width - 5, height - 5), color=(0.5, 0.5, 0.5), width=0.5)
        page.insert_text((10, 20), f"template page {i + 1}", fontsize=8)
    doc.save(path)
    return path


def write_csv(path: Path, rows: list[list[str]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return path


def write_png(path: Path, size: int = 40) -> Path:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, size, size), False)
    pix.set_rect(pix.irect, (200, 30, 30))
    pix.save(path)
    return path


def spans(page: pymupdf.Page) -> list[dict]:
    out = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for s in line["spans"]:
                if s["text"].strip() and not s["text"].startswith("template page"):
                    out.append(s)
    return out


def text_bbox(page: pymupdf.Page) -> pymupdf.Rect:
    r = pymupdf.Rect()
    for s in spans(page):
        r |= pymupdf.Rect(s["bbox"])
    return r


class Workspace:
    """A temporary project folder with a template, a CSV and a project.yaml."""

    def __init__(self, root: Path):
        self.root = root
        make_template(root / "template.pdf")
        write_csv(root / "guests.csv", [
            ["Name", "City", "Family"],
            ["Asha", "Surat", "yes"],
            ["Bharat", "", ""],
            ["મનોજભાઇ રોયલ", "Rajkot", "yes"],
        ])

    def project(self, body: str, name: str = "project.yaml"):
        text = textwrap.dedent(body).strip() + "\n"
        if "template:" not in text:
            text = "template: template.pdf\n" + text
        (self.root / name).write_text(text, encoding="utf-8")
        return load_project(self.root / name)

    def engine(self, body: str) -> Engine:
        return Engine(self.project(body))


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    return Workspace(tmp_path)
