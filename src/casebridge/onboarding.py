"""Staff onboarding: induction tasks and probation reviews.

Operations only. Starting onboarding seeds a standard induction
checklist (contract, payroll details, IT account request, safeguarding
and confidentiality training, clinic systems walkthrough, buddy
introduction) with due dates derived from the start date; the clinic
can add its own tasks. Mandatory tasks must be completed or waived
with a reason by a supervisor/coordinator. Probation reviews are
held by a supervisor/coordinator who is neither the new starter nor
their buddy; a final review can pass, extend probation to a recorded
new end date, or record not-passed. Completion requires every
mandatory task settled and a passed final review. Casebridge records
the process; employment decisions remain the clinic's.
"""

from collections.abc import Callable
from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

CASE_STATUSES: tuple[str, ...] = ("in_progress", "extended", "completed", "withdrawn")
TASK_CATEGORIES = ("paperwork", "it", "training", "induction", "shadowing", "other")
TASK_STATUSES = ("pending", "completed", "waived")
REVIEW_KINDS = ("day_30", "day_60", "final", "extension")
REVIEW_OUTCOMES = ("on_track", "concerns", "passed", "extended", "not_passed")
APPROVER_ROLES = validation.LEAD_ROLES
OPEN_CASE_STATUSES: tuple[str, ...] = ("in_progress", "extended")

# code, title, category, mandatory, due offset days from start
TEMPLATE_TASKS = (
    ("contract_signed", "Signed contract and right-to-work copies filed", "paperwork", 1, 7),
    ("payroll_details", "Payroll and pension details recorded", "paperwork", 1, 7),
    ("it_account", "IT account and system access requested", "it", 1, 3),
    ("safeguarding_training", "Safeguarding induction training booked", "training", 1, 30),
    ("confidentiality_training", "Confidentiality and data-protection training", "training", 1, 30),
    ("systems_walkthrough", "Casebridge and clinic systems walkthrough", "induction", 1, 14),
    ("buddy_intro", "Buddy introduction meeting held", "induction", 0, 7),
    ("shadowing", "Shadowing sessions with experienced staff", "shadowing", 0, 30),
)


def _staff_name(conn: entries.Conn, staff_id: int | None) -> entries.OptText:
    if staff_id is None:
        return None
    return str(helpers.get_row(conn, "staff", staff_id)["name"])


def _present_case_as_of(
    case: entries.Record, tasks: list[entries.Record], reviews: list[entries.Record], day: date
) -> None:
    """Show the case as it stood on ``day``, not as it stands now.

    A task completed, a review held, or a case completed or withdrawn
    after the day had not happened then, so each reads open again and
    its later detail is hidden. A waiver and a cancelled review carry
    no recorded day, so they keep today's standing; no day is invented.
    An extension held after the day likewise had not happened, though
    the probation end it replaced was overwritten and cannot be shown.
    """
    stamp = day.isoformat()
    for task in tasks:
        if task["completed_on"] and str(task["completed_on"]) > stamp:
            task["status"] = "pending"
            task["completed_on"] = None
            task["completed_by_staff_id"] = None
            task["evidence_note"] = ""
    for review in reviews:
        if review["held_on"] and str(review["held_on"]) > stamp:
            review["status"] = "scheduled"
            review["held_on"] = None
            review["outcome"] = ""
            review["summary"] = ""
            review["new_probation_ends_on"] = None
    extended = any(r["status"] == "completed" and r["outcome"] == "extended" for r in reviews)
    if case["completed_on"] and str(case["completed_on"]) > stamp:
        case["status"] = "extended" if extended else "in_progress"
        case["completed_on"] = None
        case["outcome_note"] = ""
    elif case["status"] == "extended" and not extended:
        case["status"] = "in_progress"


def _case_flags(conn: entries.Conn, case: entries.Record, day: date, case_id: int) -> None:
    case["staff_name"] = _staff_name(conn, int(case["staff_id"]))
    case["buddy_name"] = _staff_name(conn, case["buddy_staff_id"])
    case["manager_name"] = _staff_name(conn, case["manager_staff_id"])
    tasks = helpers.select_rows(
        conn, "onboarding_tasks WHERE case_id = ? ORDER BY sort_order, due_on, id", (case_id,)
    )
    reviews = helpers.select_rows(
        conn, "probation_reviews WHERE case_id = ? ORDER BY due_on, id", (case_id,)
    )
    _present_case_as_of(case, tasks, reviews, day)
    for task in tasks:
        task["overdue"] = task["status"] == "pending" and str(task["due_on"]) < day.isoformat()
        task["mandatory"] = bool(task["mandatory"])
    case["tasks"] = tasks
    for review in reviews:
        review["reviewer_name"] = _staff_name(conn, int(review["reviewer_staff_id"]))
        review["overdue"] = (
            review["status"] == "scheduled" and str(review["due_on"]) < day.isoformat()
        )
    case["reviews"] = reviews
    mandatory = [t for t in tasks if t["mandatory"]]
    settled = [t for t in mandatory if t["status"] in ("completed", "waived")]
    case["mandatory_total"] = len(mandatory)
    case["mandatory_settled"] = len(settled)
    case["mandatory_pending"] = len(mandatory) - len(settled)
    case["overdue_tasks"] = sum(1 for t in tasks if t["overdue"])
    case["tasks_complete_pct"] = round(100 * len(settled) / len(mandatory)) if mandatory else 100
    case["probation_days_remaining"] = (
        date.fromisoformat(str(case["probation_ends_on"])) - day
    ).days
    case["final_review_passed"] = any(
        r["kind"] == "final" and r["status"] == "completed" and r["outcome"] == "passed"
        for r in reviews
    )


case_detail: Callable[..., entries.Record] = listing.detail_maker(
    "onboarding_cases", _case_flags, id_name="case_id"
)


def start_onboarding(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    start_on: object,
    probation_ends_on: object,
    buddy_staff_id: int | None = None,
    manager_staff_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor, start = helpers.actor_date(actor, start_on, "start_on")
    probation_end = validation.parse_date(probation_ends_on, "probation_ends_on")
    if probation_end <= start:
        raise ValidationError("probation_ends_on must be after start_on")
    if (probation_end - start).days > 366:
        raise ValidationError("probation may not exceed one year")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, staff_id)
        for label, other in (("buddy", buddy_staff_id), ("manager", manager_staff_id)):
            if other is not None:
                if other == staff_id:
                    raise ValidationError(f"{label} cannot be the new starter")
                helpers.active_staff(conn, other)
        if buddy_staff_id is not None and buddy_staff_id == manager_staff_id:
            raise ValidationError("buddy and manager must be different people")
        open_case = conn.execute(
            "SELECT id FROM onboarding_cases WHERE staff_id = ? AND status IN (?, ?)",
            (staff_id, *OPEN_CASE_STATUSES),
        ).fetchone()
        if open_case is not None:
            raise RuleError(f"staff {staff_id} already has open onboarding case {open_case['id']}")
        case_id = helpers.insert_fields(
            conn,
            "onboarding_cases",
            "staff_id buddy_staff_id manager_staff_id start_on probation_ends_on note",
            (
                staff_id,
                buddy_staff_id,
                manager_staff_id,
                start.isoformat(),
                probation_end.isoformat(),
                note,
            ),
        )
        for index, (code, title, category, mandatory, offset) in enumerate(TEMPLATE_TASKS):
            due = min(start + timedelta(days=offset), probation_end)
            helpers.insert_fields(
                conn,
                "onboarding_tasks",
                "case_id code title category mandatory due_on sort_order",
                (case_id, code, title, category, mandatory, due.isoformat(), index),
            )
        helpers.audit(
            conn, actor, "onboarding.start", "onboarding_cases", case_id, start.isoformat()
        )
        return case_detail(conn, case_id, as_of=start)


def _open_case(conn: entries.Conn, case_id: int) -> entries.Row:
    case = helpers.get_row(conn, "onboarding_cases", case_id)
    if case["status"] not in OPEN_CASE_STATUSES:
        raise StateError(f"onboarding case {case_id} is {case['status']}")
    return case


def add_task(
    store: Store,
    actor: str,
    *,
    case_id: int,
    code: str,
    title: str,
    due_on: object,
    category: str = "induction",
    mandatory: bool = True,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=60).lower().replace(" ", "_")
    title = validation.require_text(title, "title")
    category = validation.require_choice(category, "category", TASK_CATEGORIES)
    due = validation.parse_date(due_on, "due_on")
    with store.write() as conn:
        case = _open_case(conn, case_id)
        if due < date.fromisoformat(str(case["start_on"])):
            raise ValidationError("due_on must not be before the start date")
        if conn.execute(
            "SELECT id FROM onboarding_tasks WHERE case_id = ? AND code = ?", (case_id, code)
        ).fetchone():
            raise RuleError(f"onboarding case {case_id} already has task {code}")
        sort_order = int(
            conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM onboarding_tasks WHERE case_id = ?",
                (case_id,),
            ).fetchone()[0]
        )
        helpers.insert_audited(
            conn,
            actor,
            "onboarding_tasks",
            "onboarding.task_add",
            "case_id code title category mandatory due_on sort_order",
            (case_id, code, title, category, 1 if mandatory else 0, due.isoformat(), sort_order),
            audit_detail=code,
        )
        return case_detail(conn, case_id)


def complete_task(
    store: Store,
    actor: str,
    task_id: int,
    *,
    completed_by_staff_id: int,
    on: object = None,
    evidence_note: str = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    evidence_note = validation.optional_text(evidence_note, "evidence_note")
    with store.write() as conn:
        task = helpers.fetch_status(conn, "onboarding_tasks", task_id, "pending", "onboarding task")
        case = _open_case(conn, int(task["case_id"]))
        if day < date.fromisoformat(str(case["start_on"])):
            raise ValidationError("completion date must not be before the start date")
        helpers.active_staff(conn, completed_by_staff_id)
        if task["mandatory"] and not evidence_note:
            raise ValidationError("completing a mandatory task requires an evidence note")
        helpers.update_fields(
            conn,
            "onboarding_tasks",
            task_id,
            "status completed_on completed_by_staff_id evidence_note",
            ("completed", day.isoformat(), completed_by_staff_id, evidence_note),
        )
        helpers.audit(conn, actor, "onboarding.task_complete", "onboarding_tasks", task_id)
        return case_detail(conn, int(task["case_id"]), as_of=day)


def waive_task(
    store: Store, actor: str, task_id: int, *, waived_by_staff_id: int, reason: str
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason")
    with store.write() as conn:
        task = helpers.fetch_status(conn, "onboarding_tasks", task_id, "pending", "onboarding task")
        case = _open_case(conn, int(task["case_id"]))
        waived_by = helpers.active_staff(conn, waived_by_staff_id)
        if waived_by["role"] not in APPROVER_ROLES:
            raise RuleError("waiving an onboarding task needs a supervisor or coordinator")
        if waived_by_staff_id == int(case["staff_id"]):
            raise RuleError("the new starter cannot waive their own tasks")
        helpers.update_fields(
            conn,
            "onboarding_tasks",
            task_id,
            "status waived_reason completed_by_staff_id",
            ("waived", reason, waived_by_staff_id),
        )
        helpers.audit(conn, actor, "onboarding.task_waive", "onboarding_tasks", task_id)
        return case_detail(conn, int(task["case_id"]))


def schedule_review(
    store: Store, actor: str, *, case_id: int, kind: str, due_on: object, reviewer_staff_id: int
) -> entries.Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", REVIEW_KINDS)
    due = validation.parse_date(due_on, "due_on")
    with store.write() as conn:
        case = _open_case(conn, case_id)
        if due < date.fromisoformat(str(case["start_on"])):
            raise ValidationError("due_on must not be before the start date")
        reviewer = helpers.active_staff(conn, reviewer_staff_id)
        if reviewer["role"] not in APPROVER_ROLES:
            raise RuleError("probation reviews need a supervisor or coordinator reviewer")
        if reviewer_staff_id == int(case["staff_id"]):
            raise RuleError("the new starter cannot review themselves")
        if case["buddy_staff_id"] is not None and reviewer_staff_id == int(case["buddy_staff_id"]):
            raise RuleError("the buddy cannot also be the probation reviewer")
        if (
            kind == "final"
            and conn.execute(
                "SELECT id FROM probation_reviews WHERE case_id = ? AND kind = 'final'"
                " AND status = 'scheduled'",
                (case_id,),
            ).fetchone()
        ):
            raise RuleError("a final probation review is already scheduled")
        helpers.insert_audited(
            conn,
            actor,
            "probation_reviews",
            "onboarding.review_schedule",
            "case_id kind due_on reviewer_staff_id",
            (case_id, kind, due.isoformat(), reviewer_staff_id),
            audit_detail=kind,
        )
        return case_detail(conn, case_id)


def complete_review(
    store: Store,
    actor: str,
    review_id: int,
    *,
    outcome: str,
    held_on: object = None,
    summary: str = "",
    new_probation_ends_on: object = None,
) -> entries.Record:
    actor, outcome, held = helpers.choice_day_inputs(
        actor, outcome, REVIEW_OUTCOMES, held_on, "outcome/held_on"
    )
    validation.require_not_future(held, "held_on")
    summary = validation.optional_text(summary, "summary", max_len=2000)
    with store.write() as conn:
        review = helpers.fetch_status(
            conn, "probation_reviews", review_id, "scheduled", "probation review"
        )
        case = _open_case(conn, int(review["case_id"]))
        kind = str(review["kind"])
        if outcome in ("passed", "not_passed") and kind != "final":
            raise ValidationError("passed/not_passed outcomes belong to the final review")
        if outcome == "extended" and kind not in ("final", "extension"):
            raise ValidationError("only a final or extension review can extend probation")
        new_end: date | None = None
        if outcome == "extended":
            if new_probation_ends_on is None:
                raise ValidationError("extending probation requires new_probation_ends_on")
            new_end = validation.parse_date(new_probation_ends_on, "new_probation_ends_on")
            current_end = date.fromisoformat(str(case["probation_ends_on"]))
            if new_end <= current_end:
                raise ValidationError("new probation end must be after the current end")
            if (new_end - date.fromisoformat(str(case["start_on"]))).days > 366:
                raise ValidationError("probation may not exceed one year in total")
            if not summary:
                raise ValidationError("extending probation requires a summary")
        elif new_probation_ends_on is not None:
            raise ValidationError("new_probation_ends_on only applies to an extension")
        if outcome in ("concerns", "not_passed") and not summary:
            raise ValidationError(f"a {outcome} outcome requires a summary")
        helpers.update_fields(
            conn,
            "probation_reviews",
            review_id,
            "status held_on outcome summary new_probation_ends_on",
            ("completed", held.isoformat(), outcome, summary, entries.iso_or_none(new_end)),
        )
        if outcome == "extended" and new_end is not None:
            helpers.update_fields(
                conn,
                "onboarding_cases",
                int(review["case_id"]),
                "status probation_ends_on",
                ("extended", new_end.isoformat()),
            )
        helpers.audit(
            conn, actor, "onboarding.review_complete", "probation_reviews", review_id, outcome
        )
        return case_detail(conn, int(review["case_id"]), as_of=held)


def complete_onboarding(
    store: Store, actor: str, case_id: int, *, on: object = None, outcome_note: str = ""
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    outcome_note = validation.optional_text(outcome_note, "outcome_note")
    with store.write() as conn:
        _open_case(conn, case_id)
        detail = case_detail(conn, case_id, as_of=day)
        if detail["mandatory_pending"]:
            raise RuleError(
                f"{detail['mandatory_pending']} mandatory onboarding task(s) still pending"
            )
        if not detail["final_review_passed"]:
            raise RuleError("onboarding cannot complete without a passed final review")
        helpers.update_fields(
            conn,
            "onboarding_cases",
            case_id,
            "status completed_on outcome_note",
            ("completed", day.isoformat(), outcome_note),
        )
        helpers.audit(conn, actor, "onboarding.complete", "onboarding_cases", case_id)
        return case_detail(conn, case_id, as_of=day)


def withdraw_onboarding(
    store: Store, actor: str, case_id: int, *, reason: str, on: object = None
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason")
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        _open_case(conn, case_id)
        helpers.update_fields(
            conn,
            "onboarding_cases",
            case_id,
            "status completed_on outcome_note",
            ("withdrawn", day.isoformat(), reason),
        )
        conn.execute(
            "UPDATE probation_reviews SET status = 'cancelled', updated_at = ?"
            " WHERE case_id = ? AND status = 'scheduled'",
            (helpers.now_iso(), case_id),
        )
        helpers.audit(conn, actor, "onboarding.withdraw", "onboarding_cases", case_id)
        return case_detail(conn, case_id, as_of=day)


from .onboarding_report import (  # noqa: E402
    list_cases as list_cases,
    onboarding_report as onboarding_report,
    schedule_standard_reviews as schedule_standard_reviews,
)
