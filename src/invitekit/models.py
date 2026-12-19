"""The project settings model.

Everything that describes *one job* (template, data, fonts, every field to print,
output naming…) lives here as data. The engine contains no event-specific values:
it only reads a validated :class:`Project`.

The same model is filled from ``project.yaml`` today and can be filled from a UI
form later; ``Project.model_json_schema()`` describes every option, its default
and its limits.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal, Optional, Union

from pydantic import (
    AfterValidator,
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    field_validator,
    model_validator,
)

from . import placeholders, selection
from .colors import parse_color

SCHEMA_VERSION = 1

Color = Annotated[str, AfterValidator(parse_color)]
Template = Annotated[str, AfterValidator(placeholders.check_syntax)]
PageSelection = Annotated[
    Union[int, str, list[Union[int, str]]], AfterValidator(selection.check_syntax)
]
Align = Literal["left", "center", "right", "justify"]
VAlign = Literal["top", "middle", "bottom"]
Rotation = Literal[0, 90, 180, 270]
IfEmpty = Literal["error", "skip", "keep"]
IfTooLong = Literal["error", "shrink"]


class _Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        coerce_numbers_to_str=True,
        validate_assignment=True,
    )


# --------------------------------------------------------------------------- geometry


class Box(_Model):
    """A rectangle on the page. Origin is the TOP-LEFT corner of the page; y grows downwards.
    Values are in the project's ``units``. Can also be written as ``[x, y, width, height]``."""

    x: float = Field(description="Distance from the left edge of the page")
    y: float = Field(description="Distance from the top edge of the page")
    width: float = Field(gt=0, description="Width of the box")
    height: float = Field(gt=0, description="Height of the box")

    @model_validator(mode="before")
    @classmethod
    def _from_list(cls, value: Any) -> Any:
        if isinstance(value, (list, tuple)):
            if len(value) != 4:
                raise ValueError("a box written as a list needs 4 numbers: [x, y, width, height]")
            return dict(zip(("x", "y", "width", "height"), value))
        return value


# --------------------------------------------------------------------------- conditions


class Condition(_Model):
    """Decides whether a field is printed (``show_if``) or a row is used (``data.where``).

    Either test one column::

        {column: Family, equals: "હા"}
        {column: Side, in: [Bride, Groom]}
        {column: Note, empty: false}

    or combine conditions with ``all`` / ``any`` / ``not``.
    """

    column: Optional[str] = Field(None, description="Column to test")
    equals: Optional[str] = None
    not_equals: Optional[str] = None
    in_: Optional[list[str]] = Field(None, alias="in", description="Value is one of these")
    not_in: Optional[list[str]] = None
    contains: Optional[str] = None
    empty: Optional[bool] = Field(None, description="true: value is blank; false: value is filled")
    ignore_case: bool = Field(False, description="Compare without caring about upper/lower case")

    all: Optional[list[Condition]] = Field(None, description="All of these must be true")
    any: Optional[list[Condition]] = Field(None, description="At least one of these must be true")
    not_: Optional[Condition] = Field(None, alias="not", description="This must be false")

    @model_validator(mode="after")
    def _one_kind(self) -> Condition:
        tests = [self.equals, self.not_equals, self.in_, self.not_in, self.contains, self.empty]
        n_tests = sum(t is not None for t in tests)
        n_groups = sum(g is not None for g in (self.all, self.any, self.not_))
        if n_groups and (self.column is not None or n_tests):
            raise ValueError("use either a column test or all/any/not, not both in the same condition")
        if n_groups > 1:
            raise ValueError("use only one of all / any / not per condition (nest them instead)")
        if not n_groups:
            if self.column is None:
                raise ValueError("a condition needs 'column' (or all / any / not)")
            if n_tests != 1:
                raise ValueError(
                    "a column condition needs exactly one test: equals, not_equals, in, not_in, contains or empty"
                )
        return self

    def columns(self) -> list[str]:
        out: list[str] = []
        if self.column is not None:
            out.append(self.column)
        for sub in (self.all or []) + (self.any or []) + ([self.not_] if self.not_ else []):
            out.extend(c for c in sub.columns() if c not in out)
        return out


# --------------------------------------------------------------------------- text style


class TextStyle(_Model):
    """How text looks. Used in ``defaults``, in named ``styles`` and directly on text fields.
    Anything left out is inherited: built-in default < defaults < style(s) < the field itself."""

    font: Optional[str] = Field(
        None, description="Name of a font listed under 'fonts'. Leave out to use built-in fonts."
    )
    size: Optional[float] = Field(None, gt=0, le=1000, description="Font size in points")
    color: Optional[Color] = Field(None, description='Text colour, e.g. "#FF0000" or red')
    align: Optional[Align] = Field(None, description="Horizontal alignment inside the box")
    valign: Optional[VAlign] = Field(None, description="Vertical alignment inside the box")
    line_height: Optional[float] = Field(
        None, gt=0, le=10, description="Line spacing as a multiple of the font size (e.g. 1.2)"
    )
    opacity: Optional[float] = Field(None, ge=0, le=1, description="0 = invisible, 1 = solid")
    bold: Optional[bool] = Field(
        None, description="Bold letters: the built-in fonts have them for Latin, Greek and Cyrillic; a chosen font "
                          "needs its bold file next to it (MyFont-Bold.ttf beside MyFont-Regular.ttf)"
    )
    italic: Optional[bool] = Field(None, description="Italic letters, like bold: the font needs its italic file")
    underline: Optional[bool] = Field(None, description="A line under the text (works with every font and script)")
    strikethrough: Optional[bool] = Field(
        None, description="A line through the text (works with every font and script; not together with underline)")
    rotate: Optional[Rotation] = Field(None, description="Rotate the text by 0, 90, 180 or 270 degrees")
    wrap: Optional[bool] = Field(
        None, description="Allow long text to continue on the next line inside the box"
    )
    if_too_long: Optional[IfTooLong] = Field(
        None, description="What to do when the text does not fit: error, or shrink it"
    )
    min_size: Optional[float] = Field(
        None, gt=0, description="Smallest font size 'shrink' may go down to (default: half the size)"
    )
    if_empty: Optional[IfEmpty] = Field(
        None,
        description="When a column used by the text is blank: error (stop that row), skip the field, or keep (print anyway)",
    )


# --------------------------------------------------------------------------- fields


class _FieldBase(_Model):
    id: str = Field(description="Unique name of the field (used in messages and the UI)")
    enabled: bool = Field(True, description="Set to false to switch the field off without deleting it")
    pages: PageSelection = Field(
        1,
        validation_alias=AliasChoices("pages", "page"),
        description='Template page(s) to print on: 1, -1 (last), "all", "2-4", "1,4" or [1, 4]',
    )
    box: Box
    show_if: Optional[Condition] = Field(None, description="Only print when this condition is true")
    behind: bool = Field(False, description="Draw underneath the template's own content")


class TextField(_FieldBase, TextStyle):
    """Text with ``{Column}`` placeholders."""

    type: Literal["text"] = "text"
    text: Template = Field(description="What to print; {Column Name} is replaced by the row's value")
    style: Union[str, list[str], None] = Field(
        None, description="Name(s) of styles from 'styles' to apply (later ones win)"
    )
    markup: Literal["plain", "html"] = Field(
        "plain", description="'html' lets you use tags like <b> or <span style=...> inside the text"
    )

    def style_names(self) -> list[str]:
        if self.style is None:
            return []
        return [self.style] if isinstance(self.style, str) else list(self.style)


class ImageField(_FieldBase):
    """A picture file (PNG, JPG, …). The path may use placeholders, e.g. ``photos/{Photo}``."""

    type: Literal["image"]
    source: Template = Field(description="Image file path, relative to the project file")
    fit: Literal["contain", "stretch"] = Field(
        "contain", description="contain = keep proportions inside the box; stretch = fill the box"
    )
    rotate: Rotation = 0
    if_empty: Optional[IfEmpty] = None


class QrField(_FieldBase):
    """A QR code, e.g. a map link or an RSVP link. ``data`` may use placeholders."""

    type: Literal["qr"]
    data: Template = Field(description="Text or link to encode")
    color: Color = "#000000"
    background: Optional[Color] = Field(None, description="Leave out for a transparent background")
    quiet_zone: int = Field(1, ge=0, le=10, description="Empty border around the code, in QR modules")
    error_correction: Literal["L", "M", "Q", "H"] = "M"
    rotate: Rotation = 0
    if_empty: Optional[IfEmpty] = None


class RectField(_FieldBase):
    """A filled and/or outlined rectangle, e.g. to cover something printed on the template."""

    type: Literal["rect"]
    fill: Optional[Color] = Field("#FFFFFF", description="Fill colour; null for no fill")
    border_color: Optional[Color] = None
    border_width: float = Field(0, ge=0, description="Border thickness in the project's units")
    corner_radius: float = Field(0, ge=0, description="Rounded corners, in the project's units")
    opacity: float = Field(1, ge=0, le=1)


AnyField = Annotated[Union[TextField, ImageField, QrField, RectField], Field(discriminator="type")]
FIELD_TYPES = ("text", "image", "qr", "rect")


# --------------------------------------------------------------------------- data & output


class DataSource(_Model):
    """Where the rows come from: an Excel workbook (.xlsx/.xlsm) or a CSV file."""

    file: str = Field(description="Path to .xlsx, .xlsm, .csv or .tsv, relative to the project file")
    sheet: Union[int, str] = Field(1, description="Sheet name, or its position (1 = first sheet)")
    header_row: int = Field(1, ge=1, description="Row that holds the column names")
    encoding: str = Field("utf-8-sig", description="Text encoding of CSV files")
    delimiter: Optional[str] = Field(
        None, min_length=1, max_length=1, description="CSV separator (default: ',' or tab for .tsv)"
    )
    where: Optional[Condition] = Field(None, description="Only use rows matching this condition")


class ImageCompression(_Model):
    """Make output files smaller by re-saving large pictures in the template."""

    dpi: int = Field(150, ge=50, le=600, description="Pictures sharper than this are reduced to it")
    quality: int = Field(80, ge=10, le=100, description="JPEG quality (higher = bigger, sharper)")


class WhatsAppSettings(_Model):
    """Sending each guest their PDF on WhatsApp Web. InviteKit opens the chat, attaches the
    PDF and types the message; you press Send for every guest yourself."""

    phone: Template = Field("{Phone}", description="The guest's WhatsApp number, usually a column such as {Phone}")
    country_code: str = Field(
        "91", pattern=r"^\d{1,4}$",
        description="Added to numbers written without a country code (91 = India). Write +code for other countries.",
    )
    message: Template = Field("", description="Text sent with the PDF; may use {Column} placeholders")
    send_as: Literal["pdf", "picture"] = Field(
        "pdf",
        description="How each guest gets their card: the PDF, or pictures (one per page) shown right in the chat",
    )


class Output(_Model):
    folder: str = Field("output", description="Folder for the generated files, relative to the project file")
    filename: Template = Field(
        "{_n}.pdf", description="Name of each row's PDF; may use {Column} placeholders"
    )
    per_row: bool = Field(True, description="Write one PDF per row")
    combined: Optional[str] = Field(
        None, description="Also write ONE PDF containing every row (e.g. for printing), with this name"
    )
    zip: Optional[str] = Field(None, description="Also pack the per-row PDFs into a .zip with this name")
    pages: PageSelection = Field("all", description="Which template pages to include in the output")
    compress_images: Optional[ImageCompression] = Field(
        None, description="Shrink pictures for smaller files (e.g. for WhatsApp)"
    )
    pictures: bool = Field(
        False, description="Also save each card as pictures (JPG, one per page) in a 'pictures' folder next to the PDFs"
    )

    @model_validator(mode="after")
    def _something_to_write(self) -> Output:
        if not self.per_row and not self.combined:
            raise ValueError("nothing would be written: set per_row: true or give a 'combined' file name")
        if self.zip and not self.per_row:
            raise ValueError("'zip' packs the per-row PDFs, so it needs per_row: true")
        return self


# --------------------------------------------------------------------------- project


class Project(_Model):
    """One job: a template, the data to fill in, and every field to print."""

    version: int = Field(SCHEMA_VERSION, ge=1, description="Settings format version")
    name: Optional[str] = Field(
        None, description="The invitation's name as shown in the editor, e.g. 'Patel wedding' (default: the folder's name)"
    )
    units: Literal["pt", "mm", "cm", "in"] = Field(
        "pt", description="Unit for boxes and borders (font sizes are always points)"
    )
    template: str = Field(description="The PDF to fill in, relative to the project file")
    data: Optional[DataSource] = Field(
        None, description="Spreadsheet with one row per output; leave out for a single output"
    )
    fonts: dict[str, str] = Field(
        default_factory=dict,
        description="Font name -> font file (.ttf/.otf). Searched next to the project, then in the bundled fonts.",
    )
    defaults: TextStyle = Field(default_factory=TextStyle, description="Style used by every text field")
    styles: dict[str, TextStyle] = Field(default_factory=dict, description="Reusable named styles")
    fields: list[AnyField] = Field(default_factory=list, description="Everything to print, in drawing order")
    output: Output = Field(default_factory=Output)
    whatsapp: Optional[WhatsAppSettings] = Field(None, description="Sending the PDFs on WhatsApp")

    _root: Path = PrivateAttr(default_factory=Path.cwd)

    # ---- input normalisation -------------------------------------------------
    @field_validator("fields", mode="before")
    @classmethod
    def _fill_type_and_id(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        out = []
        for i, item in enumerate(value, start=1):
            if isinstance(item, dict):
                item = dict(item)
                item.setdefault("type", "text")
                item.setdefault("id", f"field_{i}")
            out.append(item)
        return out

    # ---- cross-checks --------------------------------------------------------
    @model_validator(mode="after")
    def _cross_checks(self) -> Project:
        problems: list[str] = []
        if self.version > SCHEMA_VERSION:
            problems.append(
                f"this project uses settings version {self.version}, but this version of InviteKit only "
                f"understands up to version {SCHEMA_VERSION}: update InviteKit to open it"
            )
        seen: set[str] = set()
        for f in self.fields:
            if f.id in seen:
                problems.append(f"two fields are called '{f.id}'; every field id must be unique")
            seen.add(f.id)

        def font_ok(where: str, style: TextStyle) -> None:
            if style.font is not None and style.font not in self.fonts:
                known = ", ".join(self.fonts) or "none defined"
                problems.append(f"{where}: font '{style.font}' is not listed under 'fonts' ({known})")

        font_ok("defaults", self.defaults)
        for name, st in self.styles.items():
            font_ok(f"style '{name}'", st)
        for f in self.fields:
            if isinstance(f, TextField):
                font_ok(f"field '{f.id}'", f)
                for s in f.style_names():
                    if s not in self.styles:
                        known = ", ".join(self.styles) or "none defined"
                        problems.append(f"field '{f.id}': style '{s}' is not listed under 'styles' ({known})")
            if isinstance(f, RectField) and f.fill is None and (f.border_color is None or f.border_width == 0):
                problems.append(f"field '{f.id}': a rect needs a fill or a border_color with border_width")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    # ---- paths ---------------------------------------------------------------
    @property
    def root(self) -> Path:
        """Folder that relative paths in the settings are resolved against."""
        return self._root

    def set_root(self, root: Path | str) -> Project:
        self._root = Path(root).resolve()
        return self

    def resolve(self, path: str | Path) -> Path:
        p = Path(path).expanduser()
        return p if p.is_absolute() else (self._root / p)

    # ---- helpers -------------------------------------------------------------
    def field(self, field_id: str) -> AnyField:
        for f in self.fields:
            if f.id == field_id:
                return f
        raise KeyError(field_id)


Condition.model_rebuild()
Project.model_rebuild()


def known_setting_names() -> set[str]:
    """Every key that may appear anywhere in project.yaml (used for 'did you mean' hints)."""
    names: set[str] = set()
    for model in (Project, Box, Condition, TextStyle, TextField, ImageField, QrField, RectField,
                  DataSource, ImageCompression, Output, WhatsAppSettings):
        for fname, finfo in model.model_fields.items():
            names.add(finfo.alias or fname)
            if isinstance(finfo.validation_alias, AliasChoices):
                names.update(a for a in finfo.validation_alias.choices if isinstance(a, str))
    return names
