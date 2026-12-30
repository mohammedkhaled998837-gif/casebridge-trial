"""Equality monitoring: consent-based profiles, benchmarks, actions.

Operations only and aggregate-first. A profile records protected
characteristics only while consent is live; declining or withdrawing
clears every characteristic back to ``unknown`` in the same write.
Profiles never feed intake screening, eligibility, or matter
decisions. Reports suppress small cells so an aggregate can never
identify a person, and compare consented shares with recorded
population benchmarks to surface under-representation for action.
"""

from datetime import date
from typing import Any

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .declared import split_map
from .errors import RuleError, StateError, ValidationError
from .store import Store

CONSENT_STATUSES = ("not_asked", "consented", "declined", "withdrawn")
DIMENSIONS = tuple(
    "age_band gender ethnicity disability religion sexual_orientation caring_responsibility".split()
)
CATEGORIES = split_map(
    """
age_band: under_18 18_24 25_34 35_44 45_54 55_64 65_plus
gender: female male non_binary other
ethnicity: asian black mixed white arab other
disability: disabled not_disabled
religion: christian muslim jewish hindu sikh buddhist none other
sexual_orientation: heterosexual gay_lesbian bisexual other
caring_responsibility: carer not_carer
    """
)
NON_RESPONSE = ("unknown", "prefer_not_to_say")
ACTION_STATUSES = ("open", "in_progress", "done", "dropped")


def _category(dimension: str, value: object) -> str:
    allowed = CATEGORIES[dimension] + NON_RESPONSE
    return validation.require_choice(value, dimension, allowed)


def set_profile(
    store: Store,
    actor: str,
    *,
    person_id: object,
    consent_status: object = "consented",
    consent_on: object = None,
    age_band: object = "unknown",
    gender: object = "unknown",
    ethnicity: object = "unknown",
    disability: object = "unknown",
    religion: object = "unknown",
    sexual_orientation: object = "unknown",
    caring_responsibility: object = "unknown",
) -> entries.Record:
    """Create or replace a person's equality profile under consent rules."""
    actor = helpers.require_actor(actor)
    consent = validation.require_choice(consent_status, "consent_status", CONSENT_STATUSES)
    values = {
        "age_band": _category("age_band", age_band),
        "gender": _category("gender", gender),
        "ethnicity": _category("ethnicity", ethnicity),
        "disability": _category("disability", disability),
        "religion": _category("religion", religion),
        "sexual_orientation": _category("sexual_orientation", sexual_orientation),
        "caring_responsibility": _category("caring_responsibility", caring_responsibility),
    }
    if consent != "consented" and any(v not in NON_RESPONSE for v in values.values()):
        raise RuleError(
            "characteristics may only be recorded with live consent; "
            "declined/withdrawn/not_asked profiles stay unknown"
        )
    on = validation.parse_date(consent_on, "consent_on") if consent_on is not None else None
    if consent == "consented" and on is None:
        on = date.today()
    with store.write() as conn:
        helpers.get_row(conn, "persons", person_id)
        existing = conn.execute(
            "SELECT * FROM equality_profiles WHERE person_id = ?", (person_id,)
        ).fetchone()
        now = helpers.now_iso()
        columns = ", ".join(DIMENSIONS)
        marks = ", ".join("?" for _ in DIMENSIONS)
        params = [values[d] for d in DIMENSIONS]
        if existing is None:
            cursor = conn.execute(
                f"INSERT INTO equality_profiles (person_id, consent_status, consent_on,"
                f" {columns}, created_at, updated_at) VALUES (?, ?, ?, {marks}, ?, ?)",
                (person_id, consent, entries.iso_or_none(on), *params, now, now),
            )
            profile_id = helpers.last_id(cursor)
        else:
            assignments = ", ".join(f"{d} = ?" for d in DIMENSIONS)
            conn.execute(
                f"UPDATE equality_profiles SET consent_status = ?, consent_on = ?,"
                f" {assignments}, updated_at = ? WHERE id = ?",
                (consent, entries.iso_or_none(on), *params, now, existing["id"]),
            )
            profile_id = helpers.row_int(existing, "id")
        return audit_row(
            conn, actor, "equality.profile_set", "equality_profiles", profile_id, consent
        )


def withdraw_profile(
    store: Store, actor: str, profile_id: object, *, on: object = None
) -> entries.Record:
    """Withdraw consent and erase every recorded characteristic."""
    actor = helpers.require_actor(actor)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    with store.write() as conn:
        row = helpers.get_row(conn, "equality_profiles", profile_id)
        if row["consent_status"] == "withdrawn":
            raise StateError("equality profile consent is already withdrawn")
        assignments = ", ".join(f"{d} = 'unknown'" for d in DIMENSIONS)
        conn.execute(
            f"UPDATE equality_profiles SET consent_status = 'withdrawn', consent_on = ?,"
            f" {assignments}, updated_at = ? WHERE id = ?",
            (day.isoformat(), helpers.now_iso(), profile_id),
        )
        return audit_row(conn, actor, "equality.profile_withdrawn", "equality_profiles", profile_id)


def show_profile(store: Store, actor: str, profile_id: object) -> entries.Record:
    """Show one profile; the view itself is audit-logged."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        row = helpers.get_row(conn, "equality_profiles", profile_id)
        helpers.audit(
            conn, actor, "equality.profile_viewed", "equality_profiles", helpers.row_int(row, "id")
        )
        return helpers.row_dict(row)


def list_profiles(store: Store, *, consent_status: object = None) -> list[entries.Record]:
    """Metadata only: consent posture, never characteristics in bulk."""
    return listing.row_list(
        store,
        "equality_profiles|id",
        "id, person_id, consent_status, consent_on, created_at, updated_at",
        (("choice", "consent_status", consent_status, CONSENT_STATUSES),),
    )


def set_benchmark(
    store: Store,
    actor: str,
    *,
    dimension: object,
    category: object,
    population_share_bp: object,
    source: object = "",
    effective_on: object = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    dim = validation.require_choice(dimension, "dimension", DIMENSIONS)
    cat = validation.require_choice(category, "category", CATEGORIES[dim])
    share = validation.require_int(
        population_share_bp, "population_share_bp", minimum=0, maximum=10000
    )
    src = validation.optional_text(source, "source", max_len=300)
    eff = validation.parse_date(effective_on, "effective_on") if effective_on is not None else None
    with store.write() as conn:
        now = helpers.now_iso()
        conn.execute(
            "INSERT INTO equality_benchmarks (dimension, category, population_share_bp,"
            " source, effective_on, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (dimension, category) DO UPDATE SET"
            " population_share_bp = excluded.population_share_bp,"
            " source = excluded.source, effective_on = excluded.effective_on,"
            " updated_at = excluded.updated_at",
            (dim, cat, share, src, entries.iso_or_none(eff), now, now),
        )
        row = conn.execute(
            "SELECT * FROM equality_benchmarks WHERE dimension = ? AND category = ?", (dim, cat)
        ).fetchone()
        helpers.audit(
            conn, actor, "equality.benchmark_set", "equality_benchmarks", helpers.row_int(row, "id")
        )
        return helpers.row_dict(row)


list_benchmarks = listing.row_lister(
    "equality_benchmarks|dimension, category|dimension:object",
    "*",
    ("choice:dimension", DIMENSIONS),
)


def create_action(
    store: Store,
    actor: str,
    *,
    dimension: object,
    title: object,
    category: object = "",
    owner_staff_id: object = None,
    due_on: object = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    dim = validation.require_choice(dimension, "dimension", DIMENSIONS)
    cat = validation.optional_text(category, "category", max_len=60)
    if cat:
        validation.require_choice(cat, "category", CATEGORIES[dim])
    text = validation.require_text(title, "title")
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    with store.write() as conn:
        helpers.check_ref(conn, "staff", owner_staff_id)
        return helpers.insert_row(
            conn,
            actor,
            "equality_actions",
            "equality.action_created",
            dimension=dim,
            category=cat,
            title=text,
            owner_staff_id=owner_staff_id,
            due_on=due if due else None,
        )


def transition_action(
    store: Store,
    actor: str,
    action_id: object,
    *,
    to_status: object,
    evidence: object = "",
    on: object = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    status = validation.require_choice(to_status, "status", ACTION_STATUSES)
    ev = validation.optional_text(evidence, "evidence")
    day = validation.parse_date(on, "on") if on is not None else date.today()
    with store.write() as conn:
        row = helpers.get_row(conn, "equality_actions", action_id)
        current = helpers.row_text(row, "status")
        allowed = helpers.transitions(
            "open>in_progress,done,dropped;in_progress>done,dropped,open;done>;dropped>"
        )
        helpers.check_transition(current, allowed, status, "equality action")
        if status == "done" and not (ev or row["evidence"]):
            raise RuleError("completing an equality action requires evidence")
        if status == "dropped" and not ev:
            raise RuleError("dropping an equality action requires a reason in evidence")
        helpers.update_fields(
            conn,
            "equality_actions",
            action_id,
            status=status,
            evidence=ev or row["evidence"],
            completed_on=day if status in ("done", "dropped") else None,
        )
        return audit_row(
            conn, actor, "equality.action_transition", "equality_actions", action_id, status
        )


def list_actions(
    store: Store, *, status: object = None, as_of: object = None
) -> list[entries.Record]:
    day = validation.as_of_day(as_of)
    sql = "SELECT * FROM equality_actions"
    params: list[Any] = []
    if status is not None:
        sql += " WHERE status = ?"
        params.append(validation.require_choice(status, "status", ACTION_STATUSES))
    rows = helpers.query_dicts(
        store.conn, sql + " ORDER BY due_on IS NULL, due_on, id", tuple(params)
    )
    result = []
    for row in rows:
        entry = row
        entry["overdue"] = bool(
            entry["status"] in ("open", "in_progress")
            and entry["due_on"]
            and entry["due_on"] < day.isoformat()
        )
        result.append(entry)
    return result


def equality_report(store: Store, *, small_cell_threshold: object) -> entries.Record:
    """Aggregates with suppression and benchmark comparison.

    A category count below the threshold is reported as suppressed
    with no count or share, so no aggregate can single out a person.
    Shares use consented profiles with a substantive answer to that
    dimension as the denominator; non-response is reported separately.
    """
    threshold = validation.require_int(
        small_cell_threshold, "small_cell_threshold", minimum=2, maximum=20
    )
    conn = store.conn
    persons = helpers.row_count(conn, "persons")
    consent = helpers.group_counts(
        conn, "consent_status", "equality_profiles", defaults=CONSENT_STATUSES
    )
    profiled = sum(consent.values())
    benchmarks = {
        (helpers.row_text(r, "dimension"), helpers.row_text(r, "category")): helpers.row_int(
            r, "population_share_bp"
        )
        for r in helpers.query_dicts(conn, "SELECT * FROM equality_benchmarks")
    }
    dimensions: entries.Record = {}
    under_represented: list[entries.Record] = []
    for dim in DIMENSIONS:
        counts = helpers.group_counts(
            conn, dim, "equality_profiles WHERE consent_status = 'consented'"
        )
        answered = sum(counts.get(c, 0) for c in CATEGORIES[dim])
        non_response = sum(counts.get(c, 0) for c in NON_RESPONSE)
        categories = []
        for cat in CATEGORIES[dim]:
            n = counts.get(cat, 0)
            suppressed = 0 < n < threshold
            share_bp = round(10000 * n / answered) if answered and not suppressed else None
            bench = benchmarks.get((dim, cat))
            ratio = round(share_bp / bench, 2) if share_bp is not None and bench else None
            entry = {
                "category": cat,
                "count": None if suppressed else n,
                "suppressed": suppressed,
                "share_bp": share_bp,
                "benchmark_bp": bench,
                "representation_ratio": ratio,
            }
            categories.append(entry)
            if ratio is not None and ratio < 0.8:
                under_represented.append(
                    {"dimension": dim, "category": cat, "representation_ratio": ratio}
                )
        dimensions[dim] = {
            "answered": answered,
            "non_response": non_response,
            "response_rate_bp": (
                round(10000 * answered / consent["consented"]) if consent["consented"] else None
            ),
            "categories": categories,
        }
    if profiled > persons:  # pragma: no cover - FK + unique make this impossible
        raise ValidationError("more equality profiles than persons")
    actions = list_actions(store)
    return {
        "persons": persons,
        "profiles": profiled,
        "not_asked_persons": persons - profiled,
        "consent": consent,
        "consent_rate_bp": round(10000 * consent["consented"] / persons) if persons else None,
        "small_cell_threshold": threshold,
        "dimensions": dimensions,
        "under_represented": under_represented,
        "open_actions": entries.count(actions, "status=open|in_progress"),
        "overdue_actions": entries.select(actions, "overdue"),
    }
