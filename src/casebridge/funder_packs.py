"""Funder reporting packs: requirements, figures, queries, submission.

A pack is the clinic's answer to one grant reporting obligation for
one period: a checklist of required sections with evidence, figures
collected from live data or entered manually and independently
verified, and the funder's follow-up queries tracked to response.
Submission is gated on readiness; a returned pack can be corrected
and resubmitted, with the submission count preserved. Operations
only: figures are aggregates, never client-level data.
"""

import os
from datetime import date
from pathlib import Path
from typing import Any

from . import helpers, listing, validation
from .audit_tail import audit_row
from .declared import label_map
from .entries import Record
from .errors import RuleError, StateError
from .funder_figures import list_queries
from .store import Store

PACK_STATUSES = ("draft", "in_review", "submitted", "accepted", "returned")
REQUIREMENT_KINDS = tuple(
    "narrative financial outputs outcomes equality language_access case_studies "
    "safeguarding governance other".split()
)
REQUIREMENT_STATUSES = ("pending", "ready", "waived")
DEFAULT_REQUIREMENTS = label_map(
    """
narrative: Narrative report
financial: Financial statement
outputs: Outputs table
outcomes: Outcomes summary
    """
)


def create_pack(
    store: Store,
    actor: str,
    *,
    grant_id: object,
    title: object,
    period_start: object,
    period_end: object,
    due_on: object = None,
    prepared_by_staff_id: object = None,
    with_defaults: object = True,
) -> Record:
    actor, text = helpers.actor_text(actor, title, "title")
    start = validation.parse_date(period_start, "period_start")
    end = validation.parse_date(period_end, "period_end")
    if end < start:
        raise RuleError("funder pack period_end is before period_start")
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    if not isinstance(with_defaults, bool):
        raise RuleError("with_defaults must be a boolean")
    with store.write() as conn:
        grant = helpers.get_row(conn, "grants", grant_id)
        if grant["status"] in ("rejected", "closed"):
            raise StateError(f"cannot create a reporting pack for a {grant['status']} grant")
        helpers.check_ref(conn, "staff", prepared_by_staff_id)
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO funder_report_packs (grant_id, title, period_start, period_end,"
            " due_on, prepared_by_staff_id, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                grant_id,
                text,
                start.isoformat(),
                end.isoformat(),
                due.isoformat() if due else None,
                prepared_by_staff_id,
                now,
                now,
            ),
        )
        pack_id = helpers.last_id(cursor)
        if with_defaults:
            for kind, req_title in DEFAULT_REQUIREMENTS.items():
                conn.execute(
                    "INSERT INTO funder_report_requirements (pack_id, kind, title,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (pack_id, kind, req_title, now, now),
                )
        return audit_row(conn, actor, "funder.pack_created", "funder_report_packs", pack_id)


def add_requirement(
    store: Store,
    actor: str,
    *,
    pack_id: object,
    kind: object = "narrative",
    title: object,
    required: object = True,
) -> Record:
    actor, req_kind = helpers.actor_choice(actor, kind, "kind", REQUIREMENT_KINDS)
    text = validation.require_text(title, "title")
    if not isinstance(required, bool):
        raise RuleError("required must be a boolean")
    with store.write() as conn:
        pack = helpers.get_row(conn, "funder_report_packs", pack_id)
        if pack["status"] in ("submitted", "accepted"):
            raise StateError(f"cannot change requirements of a {pack['status']} pack")
        duplicate = conn.execute(
            "SELECT id FROM funder_report_requirements WHERE pack_id = ? AND kind = ?"
            " AND title = ?",
            (pack_id, req_kind, text),
        ).fetchone()
        if duplicate is not None:
            raise RuleError("that requirement already exists on this pack")
        return helpers.insert_row(
            conn,
            actor,
            "funder_report_requirements",
            "funder.requirement_added",
            pack_id=pack_id,
            kind=req_kind,
            title=text,
            required=1 if required else 0,
        )


def transition_requirement(
    store: Store,
    actor: str,
    requirement_id: object,
    *,
    to_status: object,
    evidence_ref: object = "",
    waived_reason: object = "",
) -> Record:
    actor, status, evidence = helpers.actor_choice_note(
        actor,
        to_status,
        "status",
        REQUIREMENT_STATUSES,
        evidence_ref,
        note_field="evidence_ref",
        note_max_len=500,
    )
    reason = validation.optional_text(waived_reason, "waived_reason", max_len=500)
    with store.write() as conn:
        row = helpers.get_row(conn, "funder_report_requirements", requirement_id)
        pack = helpers.get_row(conn, "funder_report_packs", int(row["pack_id"]))
        if pack["status"] in ("submitted", "accepted"):
            raise StateError(f"cannot change requirements of a {pack['status']} pack")
        if status == "ready" and not (evidence or row["evidence_ref"]):
            raise RuleError("marking a requirement ready requires an evidence reference")
        if status == "waived" and not reason:
            raise RuleError("waiving a requirement requires a reason")
        helpers.update_fields(
            conn,
            "funder_report_requirements",
            requirement_id,
            status=status,
            evidence_ref=evidence or row["evidence_ref"],
            waived_reason=reason if status == "waived" else "",
        )
        helpers.audit(
            conn,
            actor,
            "funder.requirement_transition",
            "funder_report_requirements",
            int(row["id"]),
            status,
        )
        return helpers.fetch_dict(conn, "funder_report_requirements", requirement_id)


list_requirements = listing.row_lister(
    "funder_report_requirements|pack_id, id|pack_id:object", "*", "eq:pack_id"
)


def _readiness(conn: Any, pack_id: int) -> Record:
    requirements = helpers.select_rows(
        conn, "funder_report_requirements WHERE pack_id = ? ORDER BY id", (pack_id,)
    )
    required = [r for r in requirements if r["required"]]
    ready = [r for r in required if r["status"] in ("ready", "waived")]
    figures = helpers.select_rows(
        conn, "funder_report_figures WHERE pack_id = ? ORDER BY key", (pack_id,)
    )
    verified = [f for f in figures if f["verified_by_staff_id"] is not None]
    return {
        "requirements": requirements,
        "required_total": len(required),
        "required_ready": len(ready),
        "figures": figures,
        "figures_total": len(figures),
        "figures_verified": len(verified),
        "ready_to_submit": bool(required) and len(ready) == len(required) and bool(verified),
        "readiness_pct": (round(100 * len(ready) / len(required)) if required else 0),
    }


def pack_detail(store: Store, pack_id: object) -> Record:
    pack = helpers.fetch_dict(store.conn, "funder_report_packs", pack_id)
    detail = _readiness(store.conn, int(pack["id"]))
    queries = helpers.select_rows(
        store.conn, "funder_report_queries WHERE pack_id = ? ORDER BY raised_on, id", (pack["id"],)
    )
    grant = store.conn.execute(
        "SELECT g.funder, g.reference, p.name AS programme FROM grants g"
        " JOIN programmes p ON p.id = g.programme_id WHERE g.id = ?",
        (pack["grant_id"],),
    ).fetchone()
    return {**pack, **dict(grant), **detail, "queries": queries}


def list_packs(
    store: Store, *, grant_id: object = None, status: object = None, as_of: object = None
) -> list[Record]:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    sql = (
        "SELECT pk.*, g.funder, p.name AS programme FROM funder_report_packs pk"
        " JOIN grants g ON g.id = pk.grant_id"
        " JOIN programmes p ON p.id = g.programme_id WHERE 1 = 1"
    )
    params: list[Any] = []
    if grant_id is not None:
        sql += " AND pk.grant_id = ?"
        params.append(grant_id)
    if status is not None:
        sql += " AND pk.status = ?"
        params.append(validation.require_choice(status, "status", PACK_STATUSES))
    rows = store.conn.execute(
        sql + " ORDER BY pk.due_on IS NULL, pk.due_on, pk.id", params
    ).fetchall()
    result = []
    for row in rows:
        entry = helpers.row_dict(row)
        readiness = _readiness(store.conn, int(entry["id"]))
        entry["readiness_pct"] = readiness["readiness_pct"]
        entry["ready_to_submit"] = readiness["ready_to_submit"]
        entry["overdue"] = bool(
            entry["status"] in ("draft", "in_review", "returned")
            and entry["due_on"]
            and entry["due_on"] < day.isoformat()
        )
        entry["submitted_late"] = bool(
            entry["submitted_on"] and entry["due_on"] and entry["submitted_on"] > entry["due_on"]
        )
        result.append(entry)
    return result


def transition_pack(
    store: Store,
    actor: str,
    pack_id: object,
    *,
    to_status: object,
    on: object = None,
    submitted_ref: object = "",
    feedback: object = "",
) -> Record:
    actor, status, day, ref = helpers.transition_inputs(
        actor, to_status, PACK_STATUSES, on, submitted_ref, "status/on/submitted_ref:300"
    )
    validation.require_not_future(day, "on")
    fb = validation.optional_text(feedback, "feedback")
    with store.write() as conn:
        row = helpers.get_row(conn, "funder_report_packs", pack_id)
        current = str(row["status"])
        allowed = helpers.transitions(
            "draft>in_review;in_review>draft,submitted;submitted>accepted,returned;returned>in_review;accepted>"
        )
        helpers.check_transition(current, allowed, status, "funder report pack")
        submitted_on = row["submitted_on"]
        submission_count = int(row["submission_count"])
        accepted_on = row["accepted_on"]
        effective_ref = ref or str(row["submitted_ref"])
        effective_feedback = fb or str(row["feedback"])
        if status == "submitted":
            readiness = _readiness(conn, int(row["id"]))
            if not readiness["ready_to_submit"]:
                raise RuleError(
                    "pack is not ready to submit: every required requirement must be"
                    " ready/waived and at least one figure independently verified"
                )
            if not effective_ref:
                raise RuleError("submitting a funder pack requires a submitted_ref")
            submitted_on = day.isoformat()
            submission_count += 1
        if status == "accepted":
            open_queries = helpers.row_count(
                conn, "funder_report_queries WHERE pack_id = ? AND status = 'open'", (pack_id,)
            )
            if open_queries:
                raise RuleError(f"cannot accept a pack with {open_queries} open funder quer(ies)")
            accepted_on = day.isoformat()
        if status == "returned" and not fb:
            raise RuleError("returning a funder pack requires feedback")
        helpers.update_fields(
            conn,
            "funder_report_packs",
            pack_id,
            status=status,
            submitted_on=submitted_on,
            submitted_ref=effective_ref,
            submission_count=submission_count,
            accepted_on=accepted_on,
            feedback=effective_feedback,
        )
        helpers.audit(
            conn, actor, "funder.pack_transition", "funder_report_packs", int(row["id"]), status
        )
        return helpers.fetch_dict(conn, "funder_report_packs", pack_id)


def render_pack(store: Store, pack_id: object) -> Record:
    detail = pack_detail(store, pack_id)
    lines = [
        f"# {detail['title']}",
        "",
        f"Funder: {detail['funder']}  Programme: {detail['programme']}",
        f"Period: {detail['period_start']} to {detail['period_end']}",
        f"Status: {detail['status']}  Submissions: {detail['submission_count']}",
        "",
        "## Requirements",
    ]
    for req in detail["requirements"]:
        lines.append(f"- [{req['status']}] {req['kind']}: {req['title']}")
    lines += ["", "## Figures"]
    for fig in detail["figures"]:
        verified = "verified" if fig["verified_by_staff_id"] else "unverified"
        lines.append(
            f"- {fig['label']}: {fig['value']} {fig['unit']} ({fig['source']}, {verified})"
        )
    if detail["queries"]:
        lines += ["", "## Funder queries"]
        for query in detail["queries"]:
            lines.append(f"- [{query['status']}] {query['question']}")
    return {"pack_id": int(detail["id"]), "markdown": "\n".join(lines) + "\n"}


def write_pack(store: Store, pack_id: object, path: str | Path) -> Record:
    rendered = render_pack(store, pack_id)
    target = Path(path)
    fd = helpers.open_private_file(target)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(str(rendered["markdown"]))
    return {"pack_id": rendered["pack_id"], "path": str(target)}


def _funder_pack_report_body(store: Store, day: date) -> Record:
    packs = list_packs(store, as_of=day)
    queries = list_queries(store, as_of=day)
    by_status = {status: 0 for status in PACK_STATUSES}
    for pack in packs:
        by_status[str(pack["status"])] += 1
    return {
        "as_of": day.isoformat(),
        "packs": packs,
        "by_status": by_status,
        "overdue_packs": [p for p in packs if p["overdue"]],
        "ready_to_submit": [
            p for p in packs if p["ready_to_submit"] and p["status"] == "in_review"
        ],
        "open_queries": [q for q in queries if q["status"] == "open"],
        "overdue_queries": [q for q in queries if q["overdue"]],
    }


funder_pack_report = listing.report_maker(_funder_pack_report_body)
