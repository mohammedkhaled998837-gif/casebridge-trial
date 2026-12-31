"""Written translation jobs: documents sent out and checked on return.

Operations only. A job records that a document (described by kind,
never by content) was sent for written translation between two
languages, what it was quoted, when it is due, when it came back and
who checked it. The checker cannot be the requester, so a second
pair of eyes confirms the returned document is complete before it is
used. Cost per word is derived from the actual cost and word count,
labelled as derived; a job with no word count has no rate rather
than a misleading zero. Notes never export as a CSV register.
"""

from datetime import date

from . import entries, helpers, history, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

JOB_STATUSES = ("requested", "in_progress", "delivered", "checked", "cancelled")
DOCUMENT_KINDS = ("letter", "form", "leaflet", "report", "certificate", "other")
OPEN_STATUSES = ("requested", "in_progress")


def job_detail(conn: entries.Conn, job_id: int, *, as_of: date | None = None) -> entries.Record:
    day = as_of or date.today()
    job = helpers.row_dict(helpers.get_row(conn, "translation_jobs", job_id))
    if not job["delivered_on"] or job["delivered_on"] > day.isoformat():
        history.restore(conn, "translation_jobs", job, day)
    if job["delivered_on"] and job["delivered_on"] > day.isoformat():
        job.update(status="requested", delivered_on=None, checked_on=None, actual_cost_cents=0)
    elif job["checked_on"] and job["checked_on"] > day.isoformat():
        job.update(status="delivered", checked_on=None)
    job["overdue"] = bool(job["status"] in OPEN_STATUSES and str(job["due_on"]) < day.isoformat())
    job["awaiting_check"] = job["status"] == "delivered"
    words = int(job["word_count"])
    actual = int(job["actual_cost_cents"])
    job["cost_per_word_cents"] = round(actual / words, 4) if words and actual else None
    job["variance_cents"] = actual - int(job["quoted_cost_cents"]) if actual else None
    return job


def add_job(
    store: Store,
    actor: str,
    *,
    code: str,
    requested_by_staff_id: int,
    source_language: str,
    target_language: str,
    due_on: object,
    document_kind: str = "letter",
    word_count: int = 0,
    quoted_cost_cents: int = 0,
    matter_id: int | None = None,
    person_id: int | None = None,
    supplier_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=60).upper()
    source_language = validation.require_language(source_language, "source_language")
    target_language = validation.require_language(target_language, "target_language")
    if source_language == target_language:
        raise ValidationError("source and target languages must differ")
    document_kind, word_count = helpers.choice_int(
        document_kind, "document_kind", DOCUMENT_KINDS, word_count, "word_count", 0, 10_000_000
    )
    quoted_cost_cents = validation.require_int(
        quoted_cost_cents, "quoted_cost_cents", 0, 100_000_000
    )
    due = validation.parse_date(due_on, "due_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, requested_by_staff_id)
        helpers.check_ref(conn, "matters", matter_id)
        helpers.check_ref(conn, "persons", person_id)
        helpers.check_ref(conn, "suppliers", supplier_id)
        if helpers.row_exists(conn, "translation_jobs", code=code):
            raise RuleError(f"translation job {code} already exists")
        job_id = helpers.insert_fields(
            conn,
            "translation_jobs",
            "code matter_id person_id requested_by_staff_id supplier_id "
            "source_language target_language document_kind word_count "
            "quoted_cost_cents due_on note",
            (
                code,
                matter_id,
                person_id,
                requested_by_staff_id,
                supplier_id,
                source_language,
                target_language,
                document_kind,
                word_count,
                quoted_cost_cents,
                due.isoformat(),
                note,
            ),
        )
        return audited(
            conn, actor, "translation.job_add", "translation_jobs", job_id, job_detail, code
        )


def start_job(store: Store, actor: str, job_id: int, *, note: str = "") -> entries.Record:
    actor = helpers.require_actor(actor)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        job = helpers.get_row(conn, "translation_jobs", job_id)
        if job["status"] != "requested":
            raise StateError(f"translation job {job_id} is {job['status']}")
        history.remember(conn, "translation_jobs", job)
        helpers.update_fields(
            conn,
            "translation_jobs",
            job_id,
            "status note",
            ("in_progress", note or str(job["note"])),
        )
        return audited(conn, actor, "translation.job_start", "translation_jobs", job_id, job_detail)


def deliver_job(
    store: Store,
    actor: str,
    job_id: int,
    *,
    on: object = None,
    actual_cost_cents: int | None = None,
    note: str = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    if actual_cost_cents is not None:
        actual_cost_cents = validation.require_int(
            actual_cost_cents, "actual_cost_cents", 0, 100_000_000
        )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        job = helpers.get_row(conn, "translation_jobs", job_id)
        if job["status"] not in OPEN_STATUSES:
            raise StateError(f"translation job {job_id} is {job['status']}")
        history.remember(conn, "translation_jobs", job, day)
        helpers.update_fields(
            conn,
            "translation_jobs",
            job_id,
            status="delivered",
            delivered_on=day.isoformat(),
            actual_cost_cents=actual_cost_cents
            if actual_cost_cents is not None
            else int(job["actual_cost_cents"]),
            note=note or str(job["note"]),
        )
        helpers.audit(conn, actor, "translation.job_deliver", "translation_jobs", job_id, "")
        return job_detail(conn, job_id, as_of=day)


def check_job(
    store: Store,
    actor: str,
    job_id: int,
    *,
    checked_by_staff_id: int,
    on: object = None,
    note: str = "",
) -> entries.Record:
    """A second staff member confirms the returned document is complete."""
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        job = helpers.get_row(conn, "translation_jobs", job_id)
        if job["status"] != "delivered":
            raise StateError(f"translation job {job_id} is {job['status']}, not delivered")
        helpers.active_staff(conn, checked_by_staff_id)
        if checked_by_staff_id == int(job["requested_by_staff_id"]):
            raise RuleError("the checker cannot be the staff member who requested the job")
        if job["delivered_on"] and day.isoformat() < str(job["delivered_on"]):
            raise ValidationError("checked_on cannot be before delivered_on")
        history.remember(conn, "translation_jobs", job, day)
        helpers.update_fields(
            conn,
            "translation_jobs",
            job_id,
            "status checked_by_staff_id checked_on note",
            ("checked", checked_by_staff_id, day.isoformat(), note or str(job["note"])),
        )
        helpers.audit(conn, actor, "translation.job_check", "translation_jobs", job_id, "")
        return job_detail(conn, job_id, as_of=day)


def cancel_job(
    store: Store, actor: str, job_id: int, *, reason: str, on: object = None
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 500)
    day = validation.optional_date(on, "on") or date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        job = helpers.get_row(conn, "translation_jobs", job_id)
        if job["status"] not in OPEN_STATUSES:
            raise StateError(f"translation job {job_id} is {job['status']}")
        history.remember(conn, "translation_jobs", job, day)
        helpers.update_fields(
            conn, "translation_jobs", job_id, "status cancel_reason", ("cancelled", reason)
        )
        helpers.audit(conn, actor, "translation.job_cancel", "translation_jobs", job_id, "")
        return job_detail(conn, job_id, as_of=day)


list_jobs = listing.detail_lister(
    "translation_jobs|due_on, id|status:str? target_language:str? as_of:object",
    job_detail,
    (
        ("choice", "status", "status", JOB_STATUSES),
        ("language", "target_language", "target_language", "target_language"),
        ("day", "as_of"),
    ),
)


def _translation_report_body(store: Store, day: date) -> entries.Record:
    jobs = list_jobs(store, as_of=day)
    # Report entries omit notes and cancel reasons.
    rows = helpers.project_all(
        jobs,
        "job_id=id code source_language target_language document_kind word_count status "
        "due_on overdue awaiting_check quoted_cost_cents actual_cost_cents "
        "cost_per_word_cents",
    )
    by_pair: dict[str, dict[str, int]] = {}
    for j in jobs:
        if j["status"] == "cancelled":
            continue
        pair = f"{j['source_language']}->{j['target_language']}"
        bucket = by_pair.setdefault(pair, {"jobs": 0, "words": 0, "actual_cost_cents": 0})
        bucket["jobs"] += 1
        bucket["words"] += int(j["word_count"])
        bucket["actual_cost_cents"] += int(j["actual_cost_cents"])
    return {
        "as_of": day.isoformat(),
        "jobs": rows,
        "overdue": [e for e in rows if e["overdue"]],
        "awaiting_check": [e for e in rows if e["awaiting_check"]],
        "by_language_pair": by_pair,
        "totals": {
            "jobs": len(rows),
            "open": sum(1 for e in rows if e["status"] in OPEN_STATUSES),
            **helpers.flag_totals(rows, "overdue awaiting_check"),
            "checked": sum(1 for e in rows if e["status"] == "checked"),
            "cancelled": sum(1 for e in rows if e["status"] == "cancelled"),
            "quoted_cost_cents": sum(int(e["quoted_cost_cents"]) for e in rows),
            "actual_cost_cents": sum(int(e["actual_cost_cents"]) for e in rows),
        },
    }


translation_report = listing.report_maker(_translation_report_body)


def extend_due(
    store: Store, actor: str, job_id: int, *, due_on: object, reason: str
) -> entries.Record:
    """Move an open job's due date later, with the reason recorded."""
    actor, due = helpers.actor_date(actor, due_on, "due_on")
    reason = validation.require_text(reason, "reason", max_len=500)
    with store.write() as conn:
        job = helpers.get_row(conn, "translation_jobs", job_id)
        if job["status"] not in OPEN_STATUSES:
            raise StateError(f"translation job {job_id} is {job['status']}")
        if due.isoformat() <= str(job["due_on"]):
            raise ValidationError("new due_on must be after the current due date")
        history.remember(conn, "translation_jobs", job)
        helpers.update_fields(
            conn, "translation_jobs", job_id, "due_on note", (due.isoformat(), reason)
        )
        return audited(
            conn,
            actor,
            "translation.job_extend",
            "translation_jobs",
            job_id,
            job_detail,
            due.isoformat(),
        )
