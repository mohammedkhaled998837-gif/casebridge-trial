"""Onboarding case listings, report and standard review scheduling."""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Record
from .errors import RuleError
from .onboarding import CASE_STATUSES, OPEN_CASE_STATUSES, _open_case, case_detail
from .store import Store

APPROVER_ROLES = validation.LEAD_ROLES


def list_cases(store: Store, *, status: str | None = None, as_of: object = None) -> list[Record]:
    """Cases started by the as-of day, in that day's status.

    The status filter matches the status the case had on the day,
    so a case completed in April still lists as open in March;
    a case started after the day is not in the list at all.
    """
    if status is not None:
        status = validation.require_choice(status, "status", CASE_STATUSES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    rows = store.conn.execute(
        "SELECT id FROM onboarding_cases WHERE start_on <= ? ORDER BY probation_ends_on, id",
        (day.isoformat(),),
    ).fetchall()
    cases = [case_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    if status is not None:
        cases = [case for case in cases if case["status"] == status]
    return cases


def _onboarding_report_body(store: Store, day: date) -> Record:
    cases = list_cases(store, as_of=day)
    open_cases = [c for c in cases if c["status"] in OPEN_CASE_STATUSES]
    overdue_tasks = [
        {**task, "case_id": c["id"], "staff_name": c["staff_name"]}
        for c in open_cases
        for task in c["tasks"]
        if task["overdue"]
    ]
    overdue_reviews = [
        {**review, "case_id": c["id"], "staff_name": c["staff_name"]}
        for c in open_cases
        for review in c["reviews"]
        if review["overdue"]
    ]
    probation_ending = [c for c in open_cases if 0 <= int(c["probation_days_remaining"]) <= 14]
    probation_overdue = [c for c in open_cases if int(c["probation_days_remaining"]) < 0]
    return helpers.report_dict(
        day,
        cases=cases,
        open_cases=open_cases,
        overdue_tasks=overdue_tasks,
        overdue_reviews=overdue_reviews,
        probation_ending_soon=probation_ending,
        probation_overdue=probation_overdue,
        totals={
            "cases": len(cases),
            "open": len(open_cases),
            "completed": sum(1 for c in cases if c["status"] == "completed"),
            "overdue_tasks": len(overdue_tasks),
            "overdue_reviews": len(overdue_reviews),
            "probation_ending_soon": len(probation_ending),
            "probation_overdue": len(probation_overdue),
        },
    )


onboarding_report = listing.report_maker(_onboarding_report_body)


def schedule_standard_reviews(
    store: Store, actor: str, *, case_id: int, reviewer_staff_id: int
) -> Record:
    """Schedule day-30/day-60/final reviews derived from case dates.

    Day-30 and day-60 reviews are skipped when probation is too short
    to hold them before the final review (due a week before probation
    ends, or on the end date for very short probations). Kinds that
    already have a scheduled or completed review are left alone, so
    the call is safe to repeat.
    """
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        case = _open_case(conn, case_id)
        reviewer = helpers.active_staff(conn, reviewer_staff_id)
        if reviewer["role"] not in APPROVER_ROLES:
            raise RuleError("probation reviews need a supervisor or coordinator reviewer")
        if reviewer_staff_id == int(case["staff_id"]):
            raise RuleError("the new starter cannot review themselves")
        if case["buddy_staff_id"] is not None and reviewer_staff_id == int(case["buddy_staff_id"]):
            raise RuleError("the buddy cannot also be the probation reviewer")
        start = date.fromisoformat(str(case["start_on"]))
        end = date.fromisoformat(str(case["probation_ends_on"]))
        final_due = max(start, end - timedelta(days=7))
        plan = []
        for kind, offset in (("day_30", 30), ("day_60", 60)):
            due = start + timedelta(days=offset)
            if due < final_due:
                plan.append((kind, due))
        plan.append(("final", final_due))
        existing = {
            str(r["kind"])
            for r in conn.execute(
                "SELECT kind FROM probation_reviews WHERE case_id = ?"
                " AND status IN ('scheduled', 'completed')",
                (case_id,),
            ).fetchall()
        }
        created = 0
        for kind, due in plan:
            if kind in existing:
                continue
            helpers.insert_fields(
                conn,
                "probation_reviews",
                case_id=case_id,
                kind=kind,
                due_on=due.isoformat(),
                reviewer_staff_id=reviewer_staff_id,
            )
            created += 1
        helpers.audit(
            conn,
            actor,
            "onboarding.reviews_auto",
            "onboarding_cases",
            case_id,
            f"{created} scheduled",
        )
        return case_detail(conn, case_id)
