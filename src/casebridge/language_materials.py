"""Translated materials, language requests, and the access report."""

from datetime import date

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError
from .language_access import list_provisions
from .store import Store

MATERIAL_FORMATS = ("leaflet", "letter", "form", "web_page", "poster", "audio", "video")
MATERIAL_STATUSES = ("draft", "published", "under_review", "withdrawn")
REQUEST_CONTEXTS = ("intake", "appointment", "session", "outreach", "correspondence", "other")
REQUEST_STATUSES = ("open", "fulfilled", "unmet", "cancelled")


def _review_dates(reviewed_on: object, review_due_on: object) -> tuple[date | None, date | None]:
    """The material review date pair, parsed in field order."""
    reviewed = validation.optional_date(reviewed_on, "reviewed_on")
    if reviewed is not None:
        validation.require_not_future(reviewed, "reviewed_on")
    due = validation.optional_date(review_due_on, "review_due_on")
    return reviewed, due


def _require_published_review(status: str, reviewed: object) -> None:
    """A published material must carry the date it was reviewed."""
    if status == "published" and not reviewed:
        raise RuleError("publishing a translated material requires a reviewed_on date")


def add_material(
    store: Store,
    actor: str,
    *,
    title: object,
    language: object,
    format: object = "leaflet",
    version: object = "1",
    status: object = "draft",
    reviewed_on: object = None,
    review_due_on: object = None,
) -> entries.Record:
    actor, text = helpers.actor_text(actor, title, "title")
    lang = validation.require_language(language)
    fmt = validation.require_choice(format, "format", MATERIAL_FORMATS)
    ver = validation.require_text(version, "version", max_len=40)
    state = validation.require_choice(status, "status", MATERIAL_STATUSES)
    reviewed, due = _review_dates(reviewed_on, review_due_on)
    if reviewed and due and due < reviewed:
        raise RuleError("material review_due_on is before reviewed_on")
    _require_published_review(state, reviewed)
    with store.write() as conn:
        duplicate = helpers.first_row(
            conn,
            "SELECT id FROM language_materials WHERE title = ? AND language = ? AND version = ?",
            (text, lang, ver),
        )
        if duplicate is not None:
            raise RuleError("that material title/language/version already exists")
        return helpers.insert_row(
            conn,
            actor,
            "language_materials",
            "language.material_added",
            title=text,
            language=lang,
            format=fmt,
            version=ver,
            status=state,
            reviewed_on=entries.iso_or_none(reviewed),
            review_due_on=entries.iso_or_none(due),
        )


def transition_material(
    store: Store,
    actor: str,
    material_id: object,
    *,
    to_status: object,
    reviewed_on: object = None,
    review_due_on: object = None,
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", MATERIAL_STATUSES)
    reviewed, due = _review_dates(reviewed_on, review_due_on)
    with store.write() as conn:
        row = helpers.get_row(conn, "language_materials", material_id)
        current = str(row["status"])
        allowed = helpers.transitions(
            "draft>published,withdrawn;published>under_review,withdrawn;under_review>published,withdrawn;withdrawn>"
        )
        helpers.check_transition(current, allowed, status, "language material")
        effective_reviewed = reviewed.isoformat() if reviewed else row["reviewed_on"]
        effective_due = due.isoformat() if due else row["review_due_on"]
        if effective_reviewed and effective_due and effective_due < effective_reviewed:
            raise RuleError("material review_due_on is before reviewed_on")
        _require_published_review(status, effective_reviewed)
        conn.execute(
            "UPDATE language_materials SET status = ?, reviewed_on = ?, review_due_on = ?,"
            " updated_at = ? WHERE id = ?",
            (status, effective_reviewed, effective_due, helpers.now_iso(), material_id),
        )
        return audit_row(
            conn, actor, "language.material_transition", "language_materials", material_id, status
        )


def _derive_material(entry: entries.Record, day: date) -> None:
    entry["review_overdue"] = bool(
        entry["status"] == "published"
        and entry["review_due_on"]
        and entry["review_due_on"] < day.isoformat()
    )


list_materials = listing.row_lister(
    "language_materials|language, title, id|language:object status:object as_of:object",
    "*",
    ("day;language:language;choice:status", MATERIAL_STATUSES),
    derive=_derive_material,
)


def log_request(
    store: Store,
    actor: str,
    *,
    language: object,
    context: object = "intake",
    requested_on: object = None,
    intake_id: object = None,
    note: object = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    lang = validation.require_language(language)
    ctx = validation.require_choice(context, "context", REQUEST_CONTEXTS)
    requested = (
        validation.parse_date(requested_on, "requested_on")
        if requested_on is not None
        else date.today()
    )
    validation.require_not_future(requested, "requested_on")
    text = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "intakes", intake_id)
        return helpers.insert_row(
            conn,
            actor,
            "language_requests",
            "language.request_logged",
            language=lang,
            context=ctx,
            requested_on=requested.isoformat(),
            intake_id=intake_id,
            note=text,
        )


def transition_request(
    store: Store, actor: str, request_id: object, *, to_status: object, on: object = None
) -> entries.Record:
    actor, status, day = helpers.choice_day_inputs(
        actor, to_status, REQUEST_STATUSES, on, "status/on"
    )
    validation.require_not_future(day, "on")
    with store.write() as conn:
        row = helpers.get_row(conn, "language_requests", request_id)
        if row["status"] != "open":
            raise StateError(f"language request is already {row['status']}")
        if status == "open":
            raise StateError("language request is already open")
        if day.isoformat() < str(row["requested_on"]):
            raise RuleError("language request outcome date is before requested_on")
        conn.execute(
            "UPDATE language_requests SET status = ?, fulfilled_on = ?, updated_at = ?"
            " WHERE id = ?",
            (
                status,
                day.isoformat() if status == "fulfilled" else None,
                helpers.now_iso(),
                request_id,
            ),
        )
        return audit_row(
            conn, actor, "language.request_transition", "language_requests", request_id, status
        )


def _derive_request(entry: entries.Record, day: date) -> None:
    requested = date.fromisoformat(str(entry["requested_on"]))
    end = date.fromisoformat(str(entry["fulfilled_on"])) if entry["fulfilled_on"] else day
    entry["wait_days"] = max(0, (end - requested).days)


list_requests = listing.row_lister(
    "language_requests|requested_on, id|language:object status:object as_of:object",
    "*",
    ("day;language:language;choice:status", REQUEST_STATUSES),
    derive=_derive_request,
)


def _spoken_languages(store: Store, table: str) -> set[str]:
    """Languages active staff or interpreters declare, as a set.

    ``table`` is one of the two declared rosters; anything else is
    refused rather than interpolated into the query.
    """
    if table not in ("staff", "interpreters"):
        raise RuleError(f"unknown language roster: {table!r}")
    languages: set[str] = set()
    for row in store.conn.execute(f"SELECT languages FROM {table} WHERE active = 1").fetchall():
        languages.update(part.strip() for part in str(row["languages"]).split(",") if part.strip())
    return languages


def language_report(store: Store, *, as_of: object = None) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    conn = store.conn
    demand_rows = conn.execute(
        "SELECT language, COUNT(*) AS n FROM persons GROUP BY language ORDER BY n DESC, language"
    ).fetchall()
    total_persons = entries.total(demand_rows, "n")
    staff_languages = _spoken_languages(store, "staff")
    interpreter_languages = _spoken_languages(store, "interpreters")
    active_plan = helpers.first_row(
        conn,
        "SELECT * FROM language_access_plans WHERE status = 'active'"
        " ORDER BY period_start DESC LIMIT 1",
    )
    provisions = list_provisions(store, plan_id=int(active_plan["id"])) if active_plan else []
    in_place = {str(p["language"]) for p in provisions if p["status"] == "in_place"}
    materials = list_materials(store, as_of=day)
    published_languages = {str(m["language"]) for m in materials if m["status"] == "published"}
    requests = list_requests(store, as_of=day)
    demand = []
    covered_persons = 0
    gaps = []
    for row in demand_rows:
        lang = str(row["language"])
        n = int(row["n"])
        covered = lang in in_place or lang in staff_languages or lang in interpreter_languages
        if covered:
            covered_persons += n
        entry = {
            "language": lang,
            "persons": n,
            "share_bp": round(10000 * n / total_persons) if total_persons else None,
            "staff_cover": lang in staff_languages,
            "interpreter_cover": lang in interpreter_languages,
            "provision_in_place": lang in in_place,
            "published_materials": sum(
                1 for m in materials if m["language"] == lang and m["status"] == "published"
            ),
            "open_requests": sum(
                1 for r in requests if r["language"] == lang and r["status"] == "open"
            ),
            "unmet_requests": sum(
                1 for r in requests if r["language"] == lang and r["status"] == "unmet"
            ),
            "covered": covered,
        }
        demand.append(entry)
        if not covered:
            gaps.append(entry)
    fulfilled = helpers.matching(requests, "status", "fulfilled")
    decided = entries.select(requests, "status=fulfilled|unmet")
    coverage_bp = round(10000 * covered_persons / total_persons) if total_persons else None
    return {
        "as_of": day.isoformat(),
        "total_persons": total_persons,
        "demand": demand,
        "gaps": gaps,
        "coverage_bp": coverage_bp,
        "active_plan": helpers.row_dict(active_plan) if active_plan else None,
        "target_met": bool(
            active_plan
            and coverage_bp is not None
            and coverage_bp >= int(active_plan["target_coverage_bp"])
        ),
        "provision_cost_cents": entries.total(provisions, "cost_cents"),
        "materials_review_overdue": entries.select(materials, "review_overdue"),
        "published_material_languages": sorted(published_languages),
        "requests": {
            "open": entries.count(requests, "status=open"),
            "fulfilled": len(fulfilled),
            "unmet": entries.count(requests, "status=unmet"),
            "fulfilment_rate_bp": (
                round(10000 * len(fulfilled) / len(decided)) if decided else None
            ),
            "mean_wait_days": (
                round(entries.total(fulfilled, "wait_days") / len(fulfilled), 1)
                if fulfilled
                else None
            ),
        },
    }
