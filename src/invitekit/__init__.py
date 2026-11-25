"""InviteKit: fill a PDF template with spreadsheet data.

The product is called InviteKit; the Python package and the command are ``invitekit``.

Everything about a job lives in its project settings (``project.yaml`` or a UI);
the engine has no built-in knowledge of any event. Typical use from Python::

    from invitekit import load_project, Engine, build

    project = load_project("projects/my-event/project.yaml")
    with Engine(project) as engine:
        report = engine.check()          # problems, without writing anything
        result = build(project, engine=engine)
"""

__version__ = "0.2.0"

from .build import BuildResult, build
from .data import DataTable, Row, read_table
from .engine import Engine
from .errors import DataError, FontError, InviteKitError, ProjectError, TemplateError
from .models import (
    Box,
    Condition,
    DataSource,
    ImageField,
    Output,
    Project,
    QrField,
    RectField,
    TextField,
    TextStyle,
)
from .project import dump_project, load_project, project_from_dict, project_from_yaml, save_project
from .report import Problem, Report
from .tools import inspect_template, make_grid, render_preview, scaffold_project

__all__ = [
    "__version__",
    "Box", "BuildResult", "Condition", "DataError", "DataSource", "DataTable", "Engine", "FontError",
    "ImageField", "InviteKitError", "Output", "Problem", "Project", "ProjectError", "QrField", "RectField",
    "Report", "Row", "TemplateError", "TextField", "TextStyle",
    "build", "dump_project", "inspect_template", "load_project", "make_grid", "project_from_dict",
    "project_from_yaml", "read_table", "render_preview", "save_project", "scaffold_project",
]
