"""Service accreditation readiness: standards, evidence, decisions.

Frameworks hold criteria; cycles self-assess against evidence,
independently verified, with mandatory criteria gating submission
and awards requiring a completed assessor visit.
"""

from datetime import date
from typing import Any

from . import entries, helpers, validation
from .audit_tail import audit_row
from .errors import ConflictError, RuleError, StateError
from .store import Store

FRAMEWORK_STATUSES: tuple[str, ...] = ("draft", "active", "retired")
CRITERION_CATEGORIES: tuple[str, ...] = tuple(
    "governance casework_quality access people finance safeguarding data_protection other".split()
)
CYCLE_STATUSES: tuple[str, ...] = tuple(
    "preparing self_assessment evidence_review visit_scheduled submitted awarded "
    "conditional refused expired".split()
)
RESULTS = ("pending", "met", "partial", "not_met", "not_applicable")
ACTION_STATUSES: tuple[str, ...] = ("open", "in_progress", "done", "dropped")
VISIT_STATUSES = ("scheduled", "completed", "cancelled")


def create_framework(
    store: Store,
    actor: str,
    *,
    name: object,
    body: object = "",
    version: object = "1",
    valid_from: object = None,
    valid_until: object = None,
    description: object = "",
) -> entries.Record:
    actor, name_v = helpers.actor_text(actor, name, "name", 200)
    body_v = validation.optional_text(body, "body", max_len=200)
    version_v = validation.require_text(version, "version", max_len=30)
    start = validation.parse_date(valid_from, "valid_from") if valid_from is not None else None
    end = validation.parse_date(valid_until, "valid_until") if valid_until is not None else None
    if start and end and end < start:
        raise RuleError("valid_until is before valid_from")
    desc = validation.optional_text(description, "description")
    with store.write() as conn:
        clash = conn.execute(
            "SELECT id FROM accreditation_frameworks WHERE lower(name) = lower(?) AND version = ?",
            (name_v, version_v),
        ).fetchone()
        if clash is not None:
            raise ConflictError(f"framework '{name_v}' version {version_v} already exists")
        return helpers.insert_row(
            conn,
            actor,
            "accreditation_frameworks",
            "accreditation.framework_created",
            name=name_v,
            body=body_v,
            version=version_v,
            valid_from=start,
            valid_until=end,
            description=desc,
        )


def add_criterion(
    store: Store,
    actor: str,
    *,
    framework_id: object,
    code: object,
    title: object,
    category: object = "governance",
    mandatory: object = False,
    weight: object = 1,
    evidence_guidance: object = "",
) -> entries.Record:
    actor, code_v = helpers.actor_text(actor, code, "code", 50)
    title_v = validation.require_text(title, "title")
    category_v = validation.require_choice(category, "category", CRITERION_CATEGORIES)
    if not isinstance(mandatory, bool):
        raise RuleError("mandatory must be a boolean")
    weight_v, guidance = helpers.int_note(
        weight, "weight", 1, 100, evidence_guidance, "evidence_guidance"
    )
    with store.write() as conn:
        framework = helpers.get_row(conn, "accreditation_frameworks", framework_id)
        if framework["status"] == "retired":
            raise StateError("criteria cannot be added to a retired framework")
        clash = conn.execute(
            "SELECT id FROM accreditation_criteria WHERE framework_id = ? AND code = ?",
            (framework_id, code_v),
        ).fetchone()
        if clash is not None:
            raise ConflictError(f"criterion code {code_v} already exists in this framework")
        return helpers.insert_row(
            conn,
            actor,
            "accreditation_criteria",
            "accreditation.criterion_added",
            framework_id=framework_id,
            code=code_v,
            title=title_v,
            category=category_v,
            mandatory=1 if mandatory else 0,
            weight=weight_v,
            evidence_guidance=guidance,
        )


def transition_framework(
    store: Store, actor: str, framework_id: object, *, to_status: object
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", FRAMEWORK_STATUSES)
    with store.write() as conn:
        row = helpers.get_row(conn, "accreditation_frameworks", framework_id)
        allowed = {"draft": {"active", "retired"}, "active": {"retired"}, "retired": set()}
        if status not in allowed[helpers.row_text(row, "status")]:
            raise StateError(f"framework cannot move {row['status']} -> {status}")
        if status == "active":
            criteria = helpers.row_count(
                conn, "accreditation_criteria WHERE framework_id = ?", (framework_id,)
            )
            if criteria == 0:
                raise RuleError("activating a framework requires at least one criterion")
        helpers.update_fields(conn, "accreditation_frameworks", framework_id, status=status)
        return audit_row(
            conn,
            actor,
            "accreditation.framework_transition",
            "accreditation_frameworks",
            framework_id,
            status,
        )


def create_cycle(
    store: Store,
    actor: str,
    *,
    framework_id: object,
    title: object,
    lead_staff_id: object = None,
    target_on: object = None,
) -> entries.Record:
    actor, title_v = helpers.actor_text(actor, title, "title", 200)
    target = validation.parse_date(target_on, "target_on") if target_on is not None else None
    with store.write() as conn:
        framework = helpers.get_row(conn, "accreditation_frameworks", framework_id)
        if framework["status"] != "active":
            raise StateError("accreditation cycles require an active framework")
        if lead_staff_id is not None:
            helpers.active_staff(conn, lead_staff_id, "cycle lead")
        live = conn.execute(
            "SELECT id FROM accreditation_cycles WHERE framework_id = ? AND status IN"
            " ('preparing', 'self_assessment', 'evidence_review', 'visit_scheduled', 'submitted')",
            (framework_id,),
        ).fetchone()
        if live is not None:
            raise ConflictError(f"framework already has live accreditation cycle {live['id']}")
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO accreditation_cycles (framework_id, title, lead_staff_id, target_on,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (framework_id, title_v, lead_staff_id, entries.iso_or_none(target), now, now),
        )
        cycle_id = helpers.last_id(cursor)
        # Every criterion starts as a pending assessment so readiness
        # denominators are honest from day one.
        for criterion in helpers.query_dicts(
            conn, "SELECT id FROM accreditation_criteria WHERE framework_id = ?", (framework_id,)
        ):
            conn.execute(
                "INSERT INTO accreditation_assessments (cycle_id, criterion_id, created_at,"
                " updated_at) VALUES (?, ?, ?, ?)",
                (cycle_id, criterion["id"], now, now),
            )
        return audit_row(
            conn, actor, "accreditation.cycle_created", "accreditation_cycles", cycle_id
        )


def _assessments(conn: Any, cycle_id: object) -> list[entries.Record]:
    return helpers.query_dicts(
        conn,
        "SELECT a.*, c.code, c.title AS criterion_title, c.category, c.mandatory, c.weight"
        " FROM accreditation_assessments a"
        " JOIN accreditation_criteria c ON c.id = a.criterion_id"
        " WHERE a.cycle_id = ? ORDER BY c.code",
        (cycle_id,),
    )


def checked_partial_credit(partial_credit_percent: int | None) -> int | None:
    """Validate the clinic's partial-credit choice; None = not assessed."""
    if partial_credit_percent is None:
        return None
    return validation.require_int(
        partial_credit_percent, "partial_credit_percent", minimum=0, maximum=100
    )


def cycle_readiness(
    store: Store, cycle_id: object, *, partial_credit_percent: int | None
) -> entries.Record:
    """Weighted readiness; partial credit is the clinic's own choice.

    ``partial_credit_percent`` must be stated explicitly: how much of
    a criterion's weight a "partial" result earns is clinic policy
    with no external source, so the program invents no fraction.
    None means readiness is not assessed when any partial exists
    (``readiness_pct`` is None); with no partial results the percent
    needs no choice and is still computed.
    """
    partial_credit_percent = checked_partial_credit(partial_credit_percent)
    cycle = helpers.fetch_dict(store.conn, "accreditation_cycles", cycle_id)
    assessments = _assessments(store.conn, cycle_id)
    applicable = [a for a in assessments if a["result"] != "not_applicable"]
    total_weight = helpers.field_sum(applicable, "weight")
    partial_weight = sum(
        helpers.row_int(a, "weight") for a in applicable if a["result"] == "partial"
    )
    earned = sum(helpers.row_int(a, "weight") for a in applicable if a["result"] == "met") + (
        partial_weight * partial_credit_percent / 100 if partial_credit_percent is not None else 0
    )
    blockers: entries.StrList = []
    for assessment in assessments:
        label = f"{assessment['code']} {assessment['criterion_title']}"
        if assessment["mandatory"] and assessment["result"] in ("pending", "not_met", "partial"):
            blockers.append(f"mandatory criterion not met: {label}")
        if assessment["result"] in ("met", "partial") and not assessment["evidence_ref"]:
            blockers.append(f"no evidence recorded: {label}")
        if assessment["result"] == "met" and assessment["verified_by_staff_id"] is None:
            blockers.append(f"met criterion not independently verified: {label}")
    open_actions = helpers.row_count(
        store.conn,
        "accreditation_actions WHERE cycle_id = ? AND status IN ('open', 'in_progress')",
        (cycle_id,),
    )
    return {
        "cycle": cycle,
        "assessments": assessments,
        "readiness_pct": (
            None
            if partial_credit_percent is None and partial_weight
            else entries.percent(earned, total_weight, digits=1, empty=0.0)
        ),
        "partial_credit_percent": partial_credit_percent,
        "criteria_total": len(assessments),
        "criteria_met": sum(1 for a in assessments if a["result"] == "met"),
        "criteria_partial": sum(1 for a in assessments if a["result"] == "partial"),
        "criteria_pending": sum(1 for a in assessments if a["result"] == "pending"),
        "mandatory_unmet": sum(
            1
            for a in assessments
            if a["mandatory"] and a["result"] in ("pending", "not_met", "partial")
        ),
        "open_actions": open_actions,
        "blockers": blockers,
        "ready_to_submit": not blockers and bool(assessments),
    }


def assess_criterion(
    store: Store,
    actor: str,
    assessment_id: object,
    *,
    result: object,
    evidence_ref: object = "",
    assessed_by_staff_id: object = None,
    on: object = None,
    note: object = "",
) -> entries.Record:
    actor, result_v = helpers.actor_choice(actor, result, "result", RESULTS)
    if result_v == "pending":
        raise RuleError("assessments cannot be returned to pending")
    evidence = validation.optional_text(evidence_ref, "evidence_ref", max_len=500)
    note_v = validation.optional_text(note, "note")
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        row = helpers.get_row(conn, "accreditation_assessments", assessment_id)
        cycle = helpers.get_row(conn, "accreditation_cycles", row["cycle_id"])
        if cycle["status"] in ("submitted", "awarded", "conditional", "refused", "expired"):
            raise StateError(f"assessments are frozen once a cycle is {cycle['status']}")
        if result_v in ("met", "partial") and not (evidence or row["evidence_ref"]):
            raise RuleError(f"a {result_v} assessment requires an evidence reference")
        if result_v == "not_applicable" and not note_v:
            raise RuleError("not_applicable requires a recorded rationale")
        helpers.check_ref(conn, "staff", assessed_by_staff_id)
        conn.execute(
            "UPDATE accreditation_assessments SET result = ?, evidence_ref = ?,"
            " assessed_by_staff_id = ?, assessed_on = ?, verified_by_staff_id = NULL,"
            " verified_on = NULL, note = ?, updated_at = ? WHERE id = ?",
            (
                result_v,
                evidence or row["evidence_ref"],
                assessed_by_staff_id
                if assessed_by_staff_id is not None
                else row["assessed_by_staff_id"],
                day.isoformat(),
                note_v or row["note"],
                helpers.now_iso(),
                assessment_id,
            ),
        )
        return audit_row(
            conn,
            actor,
            "accreditation.assessed",
            "accreditation_assessments",
            assessment_id,
            result_v,
        )


def verify_assessment(
    store: Store,
    actor: str,
    assessment_id: object,
    *,
    verified_by_staff_id: object,
    on: object = None,
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        row = helpers.get_row(conn, "accreditation_assessments", assessment_id)
        helpers.active_staff(conn, verified_by_staff_id, "verifier")
        if row["result"] == "pending":
            raise StateError("a pending assessment cannot be verified")
        if row["assessed_by_staff_id"] is not None and helpers.row_int(
            row, "assessed_by_staff_id"
        ) == int(str(verified_by_staff_id)):
            raise RuleError("the assessor cannot verify their own assessment")
        helpers.update_fields(
            conn,
            "accreditation_assessments",
            assessment_id,
            verified_by_staff_id=verified_by_staff_id,
            verified_on=day,
        )
        return audit_row(
            conn, actor, "accreditation.verified", "accreditation_assessments", assessment_id
        )


def transition_cycle(
    store: Store,
    actor: str,
    cycle_id: object,
    *,
    to_status: object,
    on: object = None,
    expires_on: object = None,
    decision_note: object = "",
) -> entries.Record:
    actor, status, day = helpers.choice_day_inputs(
        actor, to_status, CYCLE_STATUSES, on, "status/on"
    )
    validation.require_not_future(day, "on")
    expires = validation.parse_date(expires_on, "expires_on") if expires_on is not None else None
    note_v = validation.optional_text(decision_note, "decision_note")
    with store.write() as conn:
        row = helpers.get_row(conn, "accreditation_cycles", cycle_id)
        allowed = {
            "preparing": {"self_assessment"},
            "self_assessment": {"evidence_review"},
            "evidence_review": {"visit_scheduled", "submitted", "self_assessment"},
            "visit_scheduled": {"submitted", "evidence_review"},
            "submitted": {"awarded", "conditional", "refused"},
            "awarded": {"expired"},
            "conditional": {"awarded", "refused", "expired"},
            "refused": set(),
            "expired": set(),
        }
        if status not in allowed[helpers.row_text(row, "status")]:
            raise StateError(f"accreditation cycle cannot move {row['status']} -> {status}")
        if status == "submitted":
            readiness = cycle_readiness(store, cycle_id, partial_credit_percent=None)
            if not readiness["ready_to_submit"]:
                raise RuleError(
                    "cycle is not ready to submit: " + "; ".join(readiness["blockers"][:5])
                )
        if status in ("awarded", "conditional"):
            visits = helpers.row_count(
                conn,
                "accreditation_visits WHERE cycle_id = ? AND status = 'completed'",
                (cycle_id,),
            )
            if visits == 0:
                raise RuleError("an award requires a completed assessor visit")
            if status == "awarded" and expires is None and row["expires_on"] is None:
                raise RuleError("recording an award requires an expiry date")
            if status == "conditional":
                open_actions = helpers.row_count(
                    conn,
                    "accreditation_actions WHERE cycle_id = ?"
                    " AND status IN ('open', 'in_progress')",
                    (cycle_id,),
                )
                if open_actions == 0 and not note_v:
                    raise RuleError(
                        "a conditional award requires open conditions or a decision note"
                    )
        if status == "refused" and not note_v:
            raise RuleError("recording a refusal requires a decision note")
        conn.execute(
            "UPDATE accreditation_cycles SET status = ?, submitted_on = ?, decision_on = ?,"
            " expires_on = ?, decision_note = ?, updated_at = ? WHERE id = ?",
            (
                status,
                day.isoformat() if status == "submitted" else row["submitted_on"],
                day.isoformat()
                if status in ("awarded", "conditional", "refused")
                else row["decision_on"],
                expires.isoformat() if expires else row["expires_on"],
                note_v or row["decision_note"],
                helpers.now_iso(),
                cycle_id,
            ),
        )
        return audit_row(
            conn, actor, "accreditation.cycle_transition", "accreditation_cycles", cycle_id, status
        )


from .accreditation_ops import (  # noqa: E402, I001
    accreditation_report as accreditation_report,
    create_action as create_action,
    list_actions as list_actions,
    list_criteria as list_criteria,
    list_cycles as list_cycles,
    list_frameworks as list_frameworks,
    resolve_visit as resolve_visit,
    schedule_visit as schedule_visit,
    seed_default_criteria as seed_default_criteria,
    transition_action as transition_action,
)
