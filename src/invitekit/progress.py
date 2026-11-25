"""How far an invitation is: guests, boxes on the card, cards made, cards sent.

Shown in the editor's step bar and on the home screen. Reads only the settings, the guest list
and the small record files next to the PDFs; no PDF is opened.
"""

from __future__ import annotations

from typing import Any

from .build import card_states
from .data import DataTable
from .models import Project
from .whatsapp import plan_sends


def invitation_summary(project: Project, table: DataTable) -> dict[str, Any]:
    has_list = project.data is not None
    items = plan_sends(project, table) if has_list else []
    return {
        "guests": len(table.rows) if has_list else 0,
        "has_list": has_list,
        "fields": sum(f.enabled for f in project.fields),
        "cards": card_states(project, table),
        "sent": {"sent": sum(i.status == "sent" for i in items), "total": len(items)},
    }
