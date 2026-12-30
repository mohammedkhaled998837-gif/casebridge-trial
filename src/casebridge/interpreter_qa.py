"""Interpreting quality assurance.

Credentials (qualifications, registrations, DBS-style checks as
recorded by the clinic), observed-practice reviews with derived
results, and feedback/complaint tracking. Eligibility for booking
combines them: active interpreter, a verified unexpired
qualification, no open high-severity feedback, and no failed
latest review. This records administrative QA only.
"""

from datetime import date, timedelta
from typing import Any

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError
from .settings import UserChoiceSettings
from .store import Store

CREDENTIAL_KINDS = ("qualification", "registration", "background_check", "training")
FEEDBACK_CATEGORIES = ("quality", "punctuality", "conduct", "confidentiality", "other")
SEVERITIES = validation.SEVERITIES_3
REVIEW_RECENCY_DAYS = 365


def add_credential(
    store: Store,
    actor: str,
    *,
    interpreter_id: int,
    kind: str = "qualification",
    reference: str = "",
    issued_on: object = None,
    expires_on: object = None,
    verified_on: object = None,
) -> entries.Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", CREDENTIAL_KINDS)
    issued = (
        validation.require_not_future(validation.parse_date(issued_on, "issued_on"), "issued_on")
        if issued_on is not None
        else None
    )
    expires = validation.parse_date(expires_on, "expires_on") if expires_on is not None else None
    verified = (
        validation.require_not_future(
            validation.parse_date(verified_on, "verified_on"), "verified_on"
        )
        if verified_on is not None
        else None
    )
    if issued and expires and expires < issued:
        raise RuleError("expires_on must not be before issued_on")
    if verified and issued and verified < issued:
        raise RuleError("verified_on must not be before issued_on")
    with store.write() as conn:
        helpers.get_row(conn, "interpreters", interpreter_id)
        return helpers.insert_row(
            conn,
            actor,
            "interpreter_credentials",
            "interpreter.credential_add",
            "interpreter_id kind reference issued_on expires_on verified_on",
            (
                interpreter_id,
                kind,
                validation.optional_text(reference, "reference", max_len=200),
                entries.iso_or_none(issued),
                entries.iso_or_none(expires),
                entries.iso_or_none(verified),
            ),
            audit_detail=kind,
        )


def verify_credential(
    store: Store, actor: str, credential_id: int, *, on: object = None
) -> entries.Record:
    actor, when = helpers.actor_day(actor, on, "on")
    validation.require_not_future(when, "on")
    with store.write() as conn:
        credential = helpers.get_row(conn, "interpreter_credentials", credential_id)
        if not credential["active"]:
            raise StateError(f"credential {credential_id} is inactive")
        if credential["expires_on"] and when.isoformat() > str(credential["expires_on"]):
            raise RuleError("cannot verify an expired credential")
        return helpers.update_row(
            conn,
            actor,
            "interpreter_credentials",
            credential_id,
            "interpreter.credential_verify",
            "verified_on",
            (when.isoformat(),),
        )


def list_credentials(
    store: Store,
    *,
    interpreter_id: int | None = None,
    expiring_within_days: int | None = None,
    as_of: object = None,
) -> list[entries.Record]:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    sql = "SELECT * FROM interpreter_credentials WHERE active = 1"
    params: list[Any] = []
    if interpreter_id is not None:
        sql += " AND interpreter_id = ?"
        params.append(interpreter_id)
    if expiring_within_days is not None:
        days = validation.require_int(
            expiring_within_days, "expiring_within_days", minimum=0, maximum=3650
        )
        sql += " AND expires_on IS NOT NULL AND expires_on BETWEEN ? AND ?"
        params.extend([day.isoformat(), (day + timedelta(days=days)).isoformat()])
    rows = store.conn.execute(sql + " ORDER BY expires_on, id", params).fetchall()
    result = []
    for row in rows:
        credential = helpers.row_dict(row)
        credential["expired"] = bool(
            credential["expires_on"] and str(credential["expires_on"]) < day.isoformat()
        )
        credential["verified"] = credential["verified_on"] is not None
        result.append(credential)
    return result


def _derive_result(accuracy: int, terminology: int, conduct: int) -> str:
    if min(accuracy, terminology, conduct) <= 2:
        return "fail"
    if (accuracy + terminology + conduct) / 3 < 3.5:
        return "needs_support"
    return "pass"


def record_review(
    store: Store,
    actor: str,
    *,
    interpreter_id: int,
    accuracy: int,
    terminology: int,
    conduct: int,
    reviewer_staff_id: int | None = None,
    reviewed_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    scores = {
        name: validation.require_int(value, name, minimum=1, maximum=5)
        for name, value in (
            ("accuracy", accuracy),
            ("terminology", terminology),
            ("conduct", conduct),
        )
    }
    when = (
        validation.require_not_future(
            validation.parse_date(reviewed_on, "reviewed_on"), "reviewed_on"
        )
        if reviewed_on is not None
        else date.today()
    )
    result = _derive_result(scores["accuracy"], scores["terminology"], scores["conduct"])
    with store.write() as conn:
        helpers.get_row(conn, "interpreters", interpreter_id)
        helpers.check_ref(conn, "staff", reviewer_staff_id)
        cur = conn.execute(
            "INSERT INTO interpreter_reviews (interpreter_id, reviewed_on,"
            " reviewer_staff_id, accuracy, terminology, conduct, result, note, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                interpreter_id,
                when.isoformat(),
                reviewer_staff_id,
                scores["accuracy"],
                scores["terminology"],
                scores["conduct"],
                result,
                validation.optional_text(note, "note"),
                helpers.now_iso(),
            ),
        )
        review_id = helpers.last_id(cur)
        return audit_row(
            conn, actor, "interpreter.review", "interpreter_reviews", review_id, result
        )


def log_feedback(
    store: Store,
    actor: str,
    *,
    interpreter_id: int,
    category: str = "quality",
    severity: str = "low",
    received_on: object = None,
) -> entries.Record:
    actor, category = helpers.actor_choice(actor, category, "category", FEEDBACK_CATEGORIES)
    severity = validation.require_choice(severity, "severity", SEVERITIES)
    when = (
        validation.require_not_future(
            validation.parse_date(received_on, "received_on"), "received_on"
        )
        if received_on is not None
        else date.today()
    )
    with store.write() as conn:
        helpers.get_row(conn, "interpreters", interpreter_id)
        return helpers.insert_row(
            conn,
            actor,
            "interpreter_feedback",
            "interpreter.feedback",
            "interpreter_id received_on category severity",
            (interpreter_id, when.isoformat(), category, severity),
            audit_detail=severity,
        )


def resolve_feedback(
    store: Store, actor: str, feedback_id: int, *, resolution: str, on: object = None
) -> entries.Record:
    actor, resolution = helpers.actor_text(actor, resolution, "resolution")
    when = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(when, "on")
    with store.write() as conn:
        feedback = helpers.get_row(conn, "interpreter_feedback", feedback_id)
        if feedback["status"] != "open":
            raise StateError(f"feedback {feedback_id} is already {feedback['status']}")
        helpers.update_fields(
            conn,
            "interpreter_feedback",
            feedback_id,
            "status resolved_on resolution",
            ("resolved", when.isoformat(), resolution),
        )
        return audit_row(
            conn, actor, "interpreter.feedback_resolve", "interpreter_feedback", feedback_id
        )


def eligibility(store: Store, interpreter_id: int, *, as_of: object = None) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    interpreter = helpers.row_dict(helpers.get_row(store.conn, "interpreters", interpreter_id))
    reasons: entries.StrList = []
    if not interpreter["active"]:
        reasons.append("interpreter is inactive")
    qualified = store.conn.execute(
        "SELECT COUNT(*) FROM interpreter_credentials WHERE interpreter_id = ?"
        " AND kind = 'qualification' AND active = 1 AND verified_on IS NOT NULL"
        " AND (expires_on IS NULL OR expires_on >= ?)",
        (interpreter_id, day.isoformat()),
    ).fetchone()[0]
    if not qualified:
        reasons.append("no verified unexpired qualification")
    open_high = store.conn.execute(
        "SELECT COUNT(*) FROM interpreter_feedback WHERE interpreter_id = ?"
        " AND status = 'open' AND severity = 'high'",
        (interpreter_id,),
    ).fetchone()[0]
    if open_high:
        reasons.append(f"{open_high} open high-severity feedback item(s)")
    latest = store.conn.execute(
        "SELECT * FROM interpreter_reviews WHERE interpreter_id = ?"
        " ORDER BY reviewed_on DESC, id DESC LIMIT 1",
        (interpreter_id,),
    ).fetchone()
    if latest is None:
        reasons.append("no observed-practice review on record")
    else:
        if latest["result"] == "fail":
            reasons.append("latest review result is fail")
        reviewed = date.fromisoformat(str(latest["reviewed_on"]))
        if (day - reviewed).days > REVIEW_RECENCY_DAYS:
            reasons.append("latest review is over a year old")
    return {
        "interpreter_id": interpreter_id,
        "name": interpreter["name"],
        "languages": interpreter["languages"],
        "eligible": not reasons,
        "reasons": reasons,
        "latest_review_result": latest["result"] if latest else None,
    }


def _qa_report_body(store: Store, day: date, choices: UserChoiceSettings) -> entries.Record:
    interpreters = store.conn.execute("SELECT id FROM interpreters ORDER BY name, id").fetchall()
    rows = [eligibility(store, int(r["id"]), as_of=day) for r in interpreters]
    expiring = list_credentials(
        store, expiring_within_days=choices.attention_within_days, as_of=day
    )
    open_feedback = helpers.group_counts(
        store.conn, "severity", "interpreter_feedback WHERE status = 'open'"
    )
    by_language: entries.Counts = {}
    for row in rows:
        if row["eligible"]:
            for language in str(row["languages"]).split(","):
                if language:
                    by_language[language] = by_language.get(language, 0) + 1
    return {
        "as_of": day.isoformat(),
        "interpreters": rows,
        "eligible_count": sum(1 for r in rows if r["eligible"]),
        "eligible_by_language": by_language,
        "credentials_expiring_within_attention_window": expiring,
        "open_feedback_by_severity": open_feedback,
    }


def qa_report(store: Store, *, as_of: object = None, choices: UserChoiceSettings) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    return _qa_report_body(store, day, choices)


list_reviews = listing.row_lister(
    "interpreter_reviews|reviewed_on DESC, id DESC|interpreter_id:int?", "*", "eq:interpreter_id"
)


def deactivate_credential(store: Store, actor: str, credential_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        credential = helpers.get_row(conn, "interpreter_credentials", credential_id)
        if not credential["active"]:
            raise StateError(f"credential {credential_id} is already inactive")
        helpers.update_fields(conn, "interpreter_credentials", credential_id, "active", (0,))
        return audit_row(
            conn,
            actor,
            "interpreter.credential_deactivate",
            "interpreter_credentials",
            credential_id,
        )


list_feedback = listing.row_lister(
    "interpreter_feedback|CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 "
    "END, received_on, id|interpreter_id:int? status:str?",
    "*",
    ("eq:interpreter_id;choice:status", ("open", "resolved")),
)
