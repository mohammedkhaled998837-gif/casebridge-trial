"""Clinic screen topic: premises."""

from typing import Any

from . import premises, safety
from .screen_common import _form_dispatch


def page_premises(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    return f"""<h2>Equipment, safety and building</h2>
<form method="post" action="/premises"><input type="hidden" name="token" value="{token}">
<label>Building name <input name="name" required></label>
<button>Save building</button></form>
<form method="post" action="/premises-check"><input type="hidden" name="token" value="{token}">
<label>Building number <input name="premises_id" required></label>
<label>Type <input name="kind" required></label>
<label>Due <input name="due_on" required></label>
<button>Schedule building check</button></form>
<form method="post" action="/maintenance-job"><input type="hidden" name="token" value="{token}">
<label>Building number <input name="premises_id" required></label>
<label>Title <input name="title" required></label>
<label>Priority <select name="priority">
<option value="routine">Normal</option>
<option value="urgent">Urgent</option></select></label>
<button>Report repair</button></form>
<form method="post" action="/safety-incident"><input type="hidden" name="token" value="{token}">
<label>Reference <input name="reference" required></label>
<label>Description <input name="description" required></label>
<label>Date it happened <input name="occurred_on" required></label>
<label>Reported by staff number <input name="reported_by_staff_id" required></label>
<label>Severity <select name="severity">
<option value="low">Low</option>
<option value="medium">Medium</option>
<option value="high">High</option>
<option value="critical">Critical</option></select></label>
<button>Save safety incident</button></form>
"""


def handle_premises(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    return _form_dispatch(
        screen,
        path,
        form,
        actor,
        (
            ("/premises", premises.add_premises, "premises id={id}", ("name",)),
            (
                "/premises-check",
                premises.schedule_check,
                "premises check id={id}",
                ("premises_id", "kind", "due_on"),
            ),
            (
                "/maintenance-job",
                premises.report_job,
                "maintenance job id={id}",
                ("premises_id", "title", "priority"),
            ),
            (
                "/safety-incident",
                safety.report_incident,
                "safety incident id={id}",
                ("reference", "description", "occurred_on", "reported_by_staff_id", "severity"),
            ),
        ),
    )
