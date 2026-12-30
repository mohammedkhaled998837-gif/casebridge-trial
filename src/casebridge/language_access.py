"""Language access planning: demand, provisions, materials, requests.

Demand is measured from recorded person languages; provisions are
the clinic's planned response per language and channel; translated
materials carry review dates so stale translations surface; and
individual language requests log fulfilment so unmet need is
visible rather than anecdotal. Operations only.
"""

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError
from .store import Store

PLAN_STATUSES = ("draft", "active", "closed")
CHANNELS = ("interpreter", "bilingual_staff", "phone", "video", "translated_materials")
PROVISION_STATUSES = ("planned", "in_place", "gap", "retired")


def create_plan(
    store: Store,
    actor: str,
    *,
    title: object,
    period_start: object,
    period_end: object,
    owner_staff_id: object = None,
    target_coverage_bp: object = 9000,
) -> entries.Record:
    actor, text = helpers.actor_text(actor, title, "title")
    start = validation.parse_date(period_start, "period_start")
    end = validation.parse_date(period_end, "period_end")
    if end < start:
        raise RuleError("language access plan period_end is before period_start")
    target = validation.require_int(
        target_coverage_bp, "target_coverage_bp", minimum=0, maximum=10000
    )
    with store.write() as conn:
        helpers.check_ref(conn, "staff", owner_staff_id)
        return helpers.insert_row(
            conn,
            actor,
            "language_access_plans",
            "language.plan_created",
            title=text,
            period_start=start.isoformat(),
            period_end=end.isoformat(),
            owner_staff_id=owner_staff_id,
            target_coverage_bp=target,
        )


def transition_plan(
    store: Store, actor: str, plan_id: object, *, to_status: object, review_note: object = ""
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", PLAN_STATUSES)
    note = validation.optional_text(review_note, "review_note")
    with store.write() as conn:
        row = helpers.get_row(conn, "language_access_plans", plan_id)
        current = str(row["status"])
        allowed = {"draft": {"active", "closed"}, "active": {"closed"}, "closed": set()}
        if status not in allowed[current]:
            raise StateError(f"language access plan cannot move {current} -> {status}")
        if status == "active":
            provisions = helpers.row_count(
                conn, "language_provisions WHERE plan_id = ? AND status != 'retired'", (plan_id,)
            )
            if not provisions:
                raise RuleError("activating a language access plan requires a provision")
            overlap = conn.execute(
                "SELECT id FROM language_access_plans WHERE id != ? AND status = 'active'"
                " AND period_start <= ? AND period_end >= ?",
                (plan_id, row["period_end"], row["period_start"]),
            ).fetchone()
            if overlap is not None:
                raise RuleError(
                    f"language access plan {overlap['id']} is already active for this period"
                )
        if status == "closed" and current == "active" and not (note or row["review_note"]):
            raise RuleError("closing an active language access plan requires a review note")
        helpers.update_fields(
            conn,
            "language_access_plans",
            plan_id,
            status=status,
            review_note=note or row["review_note"],
        )
        return audit_row(
            conn, actor, "language.plan_transition", "language_access_plans", plan_id, status
        )


list_plans = listing.row_lister(
    "language_access_plans|period_start, id|status:object", "*", ("choice:status", PLAN_STATUSES)
)


def add_provision(
    store: Store,
    actor: str,
    *,
    plan_id: object,
    language: object,
    channel: object = "interpreter",
    provider: object = "",
    capacity_sessions: object = 0,
    status: object = "planned",
    review_on: object = None,
    cost_cents: object = 0,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    lang = validation.require_language(language)
    chan = validation.require_choice(channel, "channel", CHANNELS)
    prov = validation.optional_text(provider, "provider", max_len=300)
    capacity = validation.require_int(
        capacity_sessions, "capacity_sessions", minimum=0, maximum=100000
    )
    state = validation.require_choice(status, "status", PROVISION_STATUSES)
    review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    cost = validation.require_int(cost_cents, "cost_cents", minimum=0, maximum=10**12)
    if state == "in_place" and chan != "translated_materials" and not prov:
        raise RuleError("an in-place language provision must name its provider")
    with store.write() as conn:
        plan = helpers.get_row(conn, "language_access_plans", plan_id)
        if plan["status"] == "closed":
            raise StateError("cannot add provisions to a closed language access plan")
        duplicate = conn.execute(
            "SELECT id FROM language_provisions WHERE plan_id = ? AND language = ? AND channel = ?",
            (plan_id, lang, chan),
        ).fetchone()
        if duplicate is not None:
            raise RuleError(f"provision already exists for {lang}/{chan} on this plan")
        return helpers.insert_row(
            conn,
            actor,
            "language_provisions",
            "language.provision_added",
            plan_id=plan_id,
            language=lang,
            channel=chan,
            provider=prov,
            capacity_sessions=capacity,
            status=state,
            review_on=review.isoformat() if review else None,
            cost_cents=cost,
        )


def transition_provision(
    store: Store,
    actor: str,
    provision_id: object,
    *,
    to_status: object,
    provider: object = "",
    review_on: object = None,
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", PROVISION_STATUSES)
    prov = validation.optional_text(provider, "provider", max_len=300)
    review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    with store.write() as conn:
        row = helpers.get_row(conn, "language_provisions", provision_id)
        current = str(row["status"])
        if current == "retired" and status != "retired":
            raise StateError("a retired language provision cannot be revived")
        effective_provider = prov or str(row["provider"])
        if (
            status == "in_place"
            and row["channel"] != "translated_materials"
            and not effective_provider
        ):
            raise RuleError("an in-place language provision must name its provider")
        helpers.update_fields(
            conn,
            "language_provisions",
            provision_id,
            status=status,
            provider=effective_provider,
            review_on=review.isoformat() if review else row["review_on"],
        )
        return audit_row(
            conn,
            actor,
            "language.provision_transition",
            "language_provisions",
            provision_id,
            status,
        )


list_provisions = listing.row_lister(
    "language_provisions|language, channel, id|plan_id:object language:object status:object",
    "*",
    ("eq:plan_id;language:language;choice:status", PROVISION_STATUSES),
)
