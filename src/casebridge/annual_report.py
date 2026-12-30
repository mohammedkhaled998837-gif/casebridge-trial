"""Annual report assembly: sections, figures and publication gates.

The annual report is where the clinic accounts for itself, so the
gates are real: required sections must be written and marked
ready, every figure must be verified by a staff member who did
not prepare the report, a board member approves, and only then
can it be published. Once approved, sections and figures freeze;
before publication the approval can be cancelled back to review
(clearing the approver and date) when a figure needs correction,
but a published record is never quietly edited. Figures collected
from live data live in annual_pack.
"""

import re
from datetime import date

from . import entries, helpers, listing, validation
from .audit_tail import audit_row, audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

SECTION_KINDS = tuple(
    "chair ceo service finance governance impact involvement volunteers looking_ahead".split()
)
REQUIRED_SECTIONS = ("chair", "service", "finance", "governance", "impact", "looking_ahead")
REPORT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("in_review",),
    "in_review": ("draft", "approved"),
    "approved": ("published", "in_review"),
    "published": (),
}
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,60}$")
# Outcome breakdown figures sit beside the matters_closed headline
# figure under this prefix, one figure per outcome code, so they are
# verified and approved together with the total they break down.
OUTCOME_FIGURE_PREFIX = "matters_closed_outcome_"


def _require_editable(conn: entries.Conn, report_id: int) -> entries.Row:
    report = helpers.get_row(conn, "annual_reports", report_id)
    if report["status"] not in ("draft", "in_review"):
        raise StateError(f"annual report {report_id} is {report['status']} and frozen")
    return report


def readiness(conn: entries.Conn, report_id: int) -> entries.Record:
    report = helpers.get_row(conn, "annual_reports", report_id)
    sections = {
        str(r["kind"]): str(r["status"])
        for r in conn.execute(
            "SELECT kind, status FROM annual_report_sections WHERE report_id = ?", (report_id,)
        ).fetchall()
    }
    figures = conn.execute(
        "SELECT COUNT(*) AS total,"
        " SUM(CASE WHEN verified_on IS NOT NULL THEN 1 ELSE 0 END) AS verified"
        " FROM annual_report_figures WHERE report_id = ?",
        (report_id,),
    ).fetchone()
    missing = [kind for kind in REQUIRED_SECTIONS if kind not in sections]
    not_ready = [kind for kind in REQUIRED_SECTIONS if sections.get(kind) == "draft"]
    total_figures = int(figures["total"])
    verified = int(figures["verified"] or 0)
    checks = {
        "summary_present": bool(report["summary"]),
        "required_sections_present": not missing,
        "required_sections_ready": not missing and not not_ready,
        "figures_present": total_figures > 0,
        "figures_verified": total_figures > 0 and verified == total_figures,
    }
    passed = sum(1 for ok in checks.values() if ok)
    return {
        "checks": checks,
        "missing_sections": missing,
        "sections_not_ready": not_ready,
        "figures_total": total_figures,
        "figures_verified": verified,
        "ready": all(checks.values()),
        "readiness_pct": round(100 * passed / len(checks), 1),
    }


def report_detail(conn: entries.Conn, report_id: int) -> entries.Record:
    report = helpers.row_dict(helpers.get_row(conn, "annual_reports", report_id))
    report["sections"] = [
        {**section, "word_count": len(str(section["body"]).split())}
        for section in helpers.select_rows(
            conn, "annual_report_sections WHERE report_id = ? ORDER BY id", (report_id,)
        )
    ]
    report["figures"] = helpers.select_rows(
        conn, "annual_report_figures WHERE report_id = ? ORDER BY key", (report_id,)
    )
    report["readiness"] = readiness(conn, report_id)
    return report


def create_report(
    store: Store,
    actor: str,
    *,
    year: int,
    title: str = "",
    period_start: object = None,
    period_end: object = None,
    summary: str = "",
    prepared_by_staff_id: int | None = None,
    publication_target_on: object = None,
) -> entries.Record:
    actor, year = helpers.actor_int(actor, year, "year", 2000, 2100)
    title = validation.optional_text(title, "title") or f"Annual report {year}"
    summary = validation.optional_text(summary, "summary", max_len=5000)
    start = (
        validation.parse_date(period_start, "period_start")
        if period_start is not None
        else date(year, 1, 1)
    )
    end = (
        validation.parse_date(period_end, "period_end")
        if period_end is not None
        else date(year, 12, 31)
    )
    helpers.require_order(end, start, "period_end cannot be before period_start", error=RuleError)
    if (end - start).days > 366:
        raise RuleError("an annual report period cannot exceed a year")
    target = (
        validation.parse_date(publication_target_on, "publication_target_on")
        if publication_target_on is not None
        else None
    )
    with store.write() as conn:
        existing = conn.execute("SELECT id FROM annual_reports WHERE year = ?", (year,)).fetchone()
        if existing:
            raise RuleError(f"an annual report for {year} already exists ({existing['id']})")
        if prepared_by_staff_id is not None:
            preparer = helpers.get_row(conn, "staff", prepared_by_staff_id)
            if not preparer["active"]:
                raise RuleError(f"preparer {prepared_by_staff_id} is inactive")
        report_id = helpers.insert_audited(
            conn,
            actor,
            "annual_reports",
            "annual.create",
            year=year,
            title=title,
            period_start=start.isoformat(),
            period_end=end.isoformat(),
            summary=summary,
            prepared_by_staff_id=prepared_by_staff_id,
            publication_target_on=entries.iso_or_none(target),
            audit_detail=title,
        )
        return report_detail(conn, report_id)


def update_summary(store: Store, actor: str, report_id: int, *, summary: str) -> entries.Record:
    actor, summary = helpers.actor_text(actor, summary, "summary", 5000)
    with store.write() as conn:
        _require_editable(conn, report_id)
        helpers.update_audited(
            conn, actor, "annual_reports", report_id, "annual.summary", summary=summary
        )
        return report_detail(conn, report_id)


def transition_report(
    store: Store,
    actor: str,
    report_id: int,
    *,
    to_status: str,
    approved_by_board_member_id: int | None = None,
    on: object = None,
) -> entries.Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, tuple(REPORT_TRANSITIONS), on, "to_status/on"
    )
    if to_status in ("approved", "published"):
        validation.require_not_future(day, "on")
    with store.write() as conn:
        report = helpers.get_row(conn, "annual_reports", report_id)
        helpers.check_transition(
            report["status"], REPORT_TRANSITIONS, to_status, f"annual report {report_id}"
        )
        if to_status == "approved":
            state = readiness(conn, report_id)
            if not state["ready"]:
                blockers = [name for name, ok in state["checks"].items() if not ok]
                raise RuleError("report is not ready for approval: " + ", ".join(blockers))
            # A saved outcome breakdown that does not add up to the
            # headline figure is a known contradiction; review it
            # now rather than approving a pack that cannot export.
            figures = {
                str(r["key"]): int(r["value"])
                for r in conn.execute(
                    "SELECT key, value FROM annual_report_figures WHERE report_id = ?", (report_id,)
                ).fetchall()
            }
            breakdown = {
                key: value
                for key, value in figures.items()
                if key.startswith(OUTCOME_FIGURE_PREFIX)
            }
            if breakdown and sum(breakdown.values()) != figures.get("matters_closed"):
                raise RuleError(
                    f"matters_closed figure {figures.get('matters_closed')} does not match"
                    f" its outcome breakdown total {sum(breakdown.values())};"
                    " review the figures before approval"
                )
            if approved_by_board_member_id is None:
                raise RuleError("approval requires a board member")
            member = helpers.get_row(conn, "board_members", approved_by_board_member_id)
            if not member["active"]:
                raise RuleError(f"board member {approved_by_board_member_id} is inactive")
            helpers.update_fields(
                conn,
                "annual_reports",
                report_id,
                status="approved",
                approved_by_board_member_id=approved_by_board_member_id,
                approved_on=day.isoformat(),
            )
        elif to_status == "published":
            helpers.require_order(
                day,
                report["approved_on"],
                "published_on cannot be before approval",
                error=RuleError,
            )
            helpers.update_fields(
                conn, "annual_reports", report_id, status="published", published_on=day.isoformat()
            )
        elif to_status == "in_review" and report["status"] == "approved":
            # Cancelling an approval returns the report to review
            # for correction; the cancelled approval leaves no
            # approver or date behind, and the audit row records it.
            helpers.update_fields(
                conn,
                "annual_reports",
                report_id,
                status="in_review",
                approved_by_board_member_id=None,
                approved_on=None,
            )
        else:
            helpers.update_fields(conn, "annual_reports", report_id, status=to_status)
        return audited(
            conn, actor, "annual.transition", "annual_reports", report_id, report_detail, to_status
        )


list_reports = listing.detail_lister(
    "annual_reports|year DESC|status:str?",
    report_detail,
    ("choice:status", tuple(REPORT_TRANSITIONS)),
)


def upsert_section(
    store: Store,
    actor: str,
    *,
    report_id: int,
    kind: str,
    title: str,
    body: str = "",
    author_staff_id: int | None = None,
) -> entries.Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", SECTION_KINDS)
    title = validation.require_text(title, "title")
    body = validation.optional_text(body, "body", max_len=100000)
    with store.write() as conn:
        _require_editable(conn, report_id)
        helpers.check_ref(conn, "staff", author_staff_id)
        conn.execute(
            "INSERT INTO annual_report_sections (report_id, kind, title, body, author_staff_id,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (report_id, kind) DO UPDATE SET title = excluded.title,"
            " body = excluded.body, author_staff_id = excluded.author_staff_id,"
            " status = 'draft', updated_at = excluded.updated_at",
            (report_id, kind, title, body, author_staff_id, helpers.now_iso(), helpers.now_iso()),
        )
        helpers.audit(conn, actor, "annual.section_upsert", "annual_reports", report_id, kind)
        row = conn.execute(
            "SELECT * FROM annual_report_sections WHERE report_id = ? AND kind = ?",
            (report_id, kind),
        ).fetchone()
        return {**helpers.row_dict(row), "word_count": len(body.split())}


def transition_section(
    store: Store,
    actor: str,
    section_id: int,
    *,
    to_status: str,
    min_section_chars: int | None = None,
) -> entries.Record:
    """Mark a section ready/draft.

    ``min_section_chars`` is the clinic's own choice with no external
    source: marking ready requires stating it explicitly, and the
    program invents no minimum. Returning to draft needs no minimum.
    """
    actor, to_status = helpers.actor_choice(actor, to_status, "to_status", ("ready", "draft"))
    if min_section_chars is not None:
        min_section_chars = validation.require_int(
            min_section_chars, "min_section_chars", minimum=1, maximum=100000
        )
    if to_status == "ready" and min_section_chars is None:
        raise RuleError(
            "min_section_chars is required to mark a section ready: "
            "state your clinic's own minimum section length in characters"
        )
    with store.write() as conn:
        section = helpers.get_row(conn, "annual_report_sections", section_id)
        _require_editable(conn, int(section["report_id"]))
        body_chars = len(str(section["body"]).strip())
        if (
            to_status == "ready"
            and min_section_chars is not None
            and body_chars < min_section_chars
        ):
            raise RuleError(
                f"section '{section['kind']}' has {body_chars} characters, below your "
                f"clinic's min_section_chars={min_section_chars}, before it is ready"
            )
        result = helpers.update_row(
            conn,
            actor,
            "annual_report_sections",
            section_id,
            "annual.section_transition",
            status=to_status,
            audit_detail=(
                f"ready min_section_chars={min_section_chars}"
                if to_status == "ready"
                else to_status
            ),
        )
        return {**result, "body_chars": body_chars, "min_section_chars": min_section_chars}


list_sections = listing.row_lister(
    "annual_report_sections|id|report_id:int!",
    "*",
    "parent_only:annual_reports:report_id;eq:report_id",
)


def add_figure(
    store: Store,
    actor: str,
    *,
    report_id: int,
    key: str,
    label: str,
    value: int,
    source: str = "manual",
) -> entries.Record:
    actor, key = helpers.actor_text(actor, key, "key", 61)
    if not KEY_RE.match(key):
        raise ValidationError("figure key must be lowercase snake_case")
    label = validation.require_text(label, "label")
    value, source = helpers.int_choice(
        value, "value", -(10**12), 10**12, source, "source", ("manual", "system", "finance")
    )
    with store.write() as conn:
        _require_editable(conn, report_id)
        existing = conn.execute(
            "SELECT id FROM annual_report_figures WHERE report_id = ? AND key = ?", (report_id, key)
        ).fetchone()
        if existing:
            raise RuleError(f"figure '{key}' already exists on report {report_id}")
        return helpers.insert_row(
            conn,
            actor,
            "annual_report_figures",
            "annual.figure_add",
            report_id=report_id,
            key=key,
            label=label,
            value=value,
            source=source,
            audit_detail=key,
        )


def update_figure(store: Store, actor: str, figure_id: int, *, value: int) -> entries.Record:
    """Correcting a figure clears its verification; it must be re-checked."""
    actor, value = helpers.actor_int(actor, value, "value", -(10**12), 10**12)
    with store.write() as conn:
        figure = helpers.get_row(conn, "annual_report_figures", figure_id)
        _require_editable(conn, int(figure["report_id"]))
        helpers.update_fields(
            conn,
            "annual_report_figures",
            figure_id,
            value=value,
            verified_by_staff_id=None,
            verified_on=None,
        )
        return audit_row(conn, actor, "annual.figure_update", "annual_report_figures", figure_id)


def verify_figure(
    store: Store, actor: str, figure_id: int, *, verified_by_staff_id: int, on: object = None
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        figure = helpers.get_row(conn, "annual_report_figures", figure_id)
        report = _require_editable(conn, int(figure["report_id"]))
        verifier = helpers.get_row(conn, "staff", verified_by_staff_id)
        if not verifier["active"]:
            raise RuleError(f"verifier {verified_by_staff_id} is inactive")
        if report["prepared_by_staff_id"] == verified_by_staff_id:
            raise RuleError("the report preparer cannot verify its own figures")
        return helpers.update_row(
            conn,
            actor,
            "annual_report_figures",
            figure_id,
            "annual.figure_verify",
            verified_by_staff_id=verified_by_staff_id,
            verified_on=day.isoformat(),
        )


list_figures = listing.row_lister(
    "annual_report_figures|key|report_id:int!",
    "*",
    "parent_only:annual_reports:report_id;eq:report_id",
)
