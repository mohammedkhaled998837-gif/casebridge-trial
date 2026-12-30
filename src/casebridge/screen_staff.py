"""Clinic screen topic: staff."""

import html
from typing import Any

from . import intakes
from .errors import CasebridgeError
from .screen_common import _int_field


def page_header(screen: Any, ctx: dict[str, Any]) -> str:
    message = ctx["message"]
    matters_open = ctx["matters_open"]
    return f"""<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<title>Casebridge — Clinic day</title>
<h1>Clinic day</h1>
<progress id="busy" hidden></progress>
<p id="busy-note" hidden>Working… do not close this page</p><p>{html.escape(message)}</p>
<p>Open cases: {matters_open}</p>
"""


def page_print(screen: Any, ctx: dict[str, Any]) -> str:
    matters_open = ctx["matters_open"]
    return f"""<section class="print-summary"><h2>Print summary (names hidden)</h2>
<p>Open cases: {matters_open}. No names, contact, income or request summaries.</p>
</section>
"""


def page_actor(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    actor_options = ctx["actor_options"]
    return f"""<h2>Who is working now?</h2>
<form method="post" action="/actor"><input type="hidden" name="token" value="{token}">
<label>Current staff member <select name="actor_staff_id">{actor_options}</select></label>
<button>Choose staff member</button></form>
<p>Current actor in the audit log: {html.escape(screen._actor())}</p>
"""


def page_staff(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    return f"""<h2>1. Staff</h2>
<form method="post" action="/staff"><input type="hidden" name="token" value="{token}">
<label>Name <input name="name"
required></label>
<label>Role <select name="role">
<option value="attorney">attorney</option>
<option value="paralegal">paralegal</option>
<option value="intake_worker">intake_worker</option>
<option value="supervisor">supervisor</option>
<option value="coordinator">coordinator</option>
<option value="interpreter">interpreter</option></select></label>
<label>Languages with commas like ar,en
<input name="languages" value="ar" placeholder="ar,en"></label>
<button>Add staff</button></form>
"""


def handle_staff(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/actor":
        staff_id = _int_field(form, "actor_staff_id")
        row = screen.store.conn.execute(
            "SELECT id, name FROM staff WHERE id = ? AND active = 1", (staff_id,)
        ).fetchone()
        if row is None:
            raise CasebridgeError(f"staff {staff_id} not found or inactive")
        screen.actor_staff_id = staff_id
        return f"actor={row[1]} (staff {row[0]})"
    if path == "/staff":
        staff = intakes.add_staff(
            screen.store,
            actor,
            name=form["name"],
            role=form["role"],
            languages=form["languages"],
            capacity=screen.choices().staff_capacity,
        )
        return f"staff id={staff['id']}"
    if path == "/edit-staff":
        staff_id = _int_field(form, "staff_id")
        row = screen.store.conn.execute(
            "SELECT id, name, role, languages, capacity FROM staff WHERE id = ?", (staff_id,)
        ).fetchone()
        if row is None:
            raise CasebridgeError(f"staff {staff_id} not found")
        screen._check_stale(form, "staff_version", tuple(row))
        staff = intakes.update_staff(
            screen.store,
            actor,
            staff_id,
            name=form.get("name") or row[1],
            role=form.get("role") or row[2],
            languages=form.get("languages") or row[3],
            capacity=(_int_field(form, "capacity") if form.get("capacity") else None),
        )
        return f"staff id={staff['id']} languages={staff['languages']}"
    if path == "/deactivate-staff":
        staff = intakes.deactivate_staff(screen.store, actor, _int_field(form, "staff_id"))
        return f"staff id={staff['id']} active={staff['active']}"
    if path == "/edit-interpreter":
        interp_id = _int_field(form, "interpreter_id")
        row = screen.store.conn.execute(
            "SELECT id, name, languages, modes FROM interpreters WHERE id = ?", (interp_id,)
        ).fetchone()
        if row is None:
            raise CasebridgeError(f"interpreter {interp_id} not found")
        screen._check_stale(form, "interpreter_version", tuple(row))
        interp = intakes.update_interpreter(
            screen.store,
            actor,
            interp_id,
            name=form.get("name") or row[1],
            languages=form.get("languages") or row[2],
            modes=form.get("modes", ""),
        )
        return f"interpreter id={interp['id']} languages={interp['languages']}"
    return None
