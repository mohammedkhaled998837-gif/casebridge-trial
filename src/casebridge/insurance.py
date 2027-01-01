"""Insurance cover register and claims tracking, in integer cents.

Operations only. Casebridge records the cover the clinic holds, when
renewal action falls due, and how claims progress; it does not advise
on adequacy of cover. One active policy per cover type at a time:
renewing supersedes the old policy instead of overlapping silently.
"""

from datetime import date, timedelta

from . import helpers, history, listing, validation
from .entries import Conn, OptText, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

COVER_TYPES = tuple(
    "professional_indemnity "
    "public_liability employers_liability property cyber directors_officers other".split()
)
POLICY_STATUSES = ("draft", "active", "superseded", "lapsed", "cancelled")
CLAIM_STATUSES = ("reported", "under_review", "approved", "declined", "settled", "withdrawn")
OPEN_CLAIM_STATUSES = ("reported", "under_review", "approved")
# Cover a clinic is expected to hold; gaps are reported, not enforced.
EXPECTED_COVER = ("professional_indemnity", "public_liability", "employers_liability")


def _present_claim_as_of(conn: Conn, claim: Record, day: date) -> Record:
    """Present a claim as it stood on ``day``.

    A settlement dated after the day had not happened yet then: its
    amount and day stay out of that day's view and the claim was
    still open then, so a later settlement cannot rewrite an
    earlier month's claimed/settled money.
    """
    history.restore(conn, "insurance_claims", claim, day)
    settled_on = claim.get("settled_on")
    if settled_on and date.fromisoformat(str(settled_on)) > day:
        claim["amount_settled_cents"] = None
        claim["settled_on"] = None
        claim["open"] = True
    else:
        claim["open"] = claim["status"] in OPEN_CLAIM_STATUSES
    return claim


def policy_detail(conn: Conn, policy_id: int, *, as_of: date | None = None) -> Record:
    policy = helpers.row_dict(helpers.get_row(conn, "insurance_policies", policy_id))
    day = as_of or date.today()
    history.restore(conn, "insurance_policies", policy, day)
    ends = date.fromisoformat(str(policy["ends_on"]))
    policy["days_to_expiry"] = (ends - day).days
    policy["expired_but_active"] = policy["status"] == "active" and ends < day
    notice = int(policy["renewal_notice_days"])
    policy["renewal_due"] = bool(
        policy["status"] == "active" and day <= ends <= day + timedelta(days=notice)
    )
    claims = [
        _present_claim_as_of(conn, claim, day)
        for claim in helpers.select_rows(
            conn, "insurance_claims WHERE policy_id = ? ORDER BY reported_on, id", (policy_id,)
        )
        if date.fromisoformat(str(claim["reported_on"])) <= day
    ]
    policy["claims"] = claims
    policy["open_claims"] = sum(1 for c in claims if c["open"])
    policy["claimed_cents"] = sum(int(c["amount_claimed_cents"]) for c in claims)
    policy["settled_cents"] = sum(int(c["amount_settled_cents"] or 0) for c in claims)
    return policy


def add_policy(
    store: Store,
    actor: str,
    *,
    insurer: str,
    policy_ref: str,
    cover_type: str,
    starts_on: object,
    ends_on: object,
    premium_cents: int = 0,
    excess_cents: int = 0,
    coverage_cents: int = 0,
    renewal_notice_days: int = 30,
    owner_staff_id: int | None = None,
    supersedes_id: int | None = None,
    note: str = "",
) -> Record:
    actor, insurer = helpers.actor_text(actor, insurer, "insurer")
    policy_ref = validation.require_text(policy_ref, "policy_ref", max_len=80).upper()
    cover_type = validation.require_choice(cover_type, "cover_type", COVER_TYPES)
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    if ends <= starts:
        raise ValidationError("ends_on must be after starts_on")
    premium_cents = validation.require_int(
        premium_cents, "premium_cents", minimum=0, maximum=100_000_000
    )
    excess_cents = validation.require_int(
        excess_cents, "excess_cents", minimum=0, maximum=100_000_000
    )
    coverage_cents = validation.require_int(
        coverage_cents, "coverage_cents", minimum=0, maximum=1_000_000_000
    )
    renewal_notice_days = validation.require_int(renewal_notice_days, "renewal_notice_days", 0, 365)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id)
        if supersedes_id is not None:
            previous = helpers.get_row(conn, "insurance_policies", supersedes_id)
            if previous["cover_type"] != cover_type:
                raise RuleError(
                    "a renewal must keep the same cover type as the policy it supersedes"
                )
        if (
            conn.execute(
                "SELECT id FROM insurance_policies WHERE policy_ref = ?", (policy_ref,)
            ).fetchone()
            is not None
        ):
            raise RuleError(f"policy reference {policy_ref} already exists")
        policy_id = helpers.insert_audited(
            conn,
            actor,
            "insurance_policies",
            "insurance.policy.add",
            insurer=insurer,
            policy_ref=policy_ref,
            cover_type=cover_type,
            starts_on=starts,
            ends_on=ends,
            premium_cents=premium_cents,
            excess_cents=excess_cents,
            coverage_cents=coverage_cents,
            renewal_notice_days=renewal_notice_days,
            owner_staff_id=owner_staff_id,
            supersedes_id=supersedes_id,
            note=note,
            audit_detail=cover_type,
        )
        return policy_detail(conn, policy_id)


def renew_policy(
    store: Store,
    actor: str,
    policy_id: int,
    *,
    policy_ref: str,
    starts_on: object,
    ends_on: object,
    premium_cents: int | None = None,
    insurer: OptText = None,
    note: str = "",
) -> Record:
    """Draft a renewal inheriting cover terms from the current policy."""
    with store.write() as conn:
        previous = helpers.get_row(conn, "insurance_policies", policy_id)
        if previous["status"] in ("cancelled", "superseded"):
            raise StateError(f"policy {policy_id} is {previous['status']}; cannot renew")
        starts = validation.parse_date(starts_on, "starts_on")
        if starts <= date.fromisoformat(str(previous["starts_on"])):
            raise ValidationError("renewal must start after the current policy starts")
        inherited = {
            "insurer": insurer or str(previous["insurer"]),
            "cover_type": str(previous["cover_type"]),
            "excess_cents": int(previous["excess_cents"]),
            "coverage_cents": int(previous["coverage_cents"]),
            "renewal_notice_days": int(previous["renewal_notice_days"]),
            "owner_staff_id": previous["owner_staff_id"],
            "premium_cents": (
                premium_cents if premium_cents is not None else int(previous["premium_cents"])
            ),
        }
    return add_policy(
        store,
        actor,
        policy_ref=policy_ref,
        starts_on=starts_on,
        ends_on=ends_on,
        supersedes_id=policy_id,
        note=note,
        **inherited,
    )


def transition_policy(
    store: Store, actor: str, policy_id: int, *, to_status: str, on: object = None, note: str = ""
) -> Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, ("active", "lapsed", "cancelled"), on, "to_status/on"
    )
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    if to_status == "cancelled" and not note:
        raise ValidationError("cancelling a policy needs a note")
    with store.write() as conn:
        policy = helpers.get_row(conn, "insurance_policies", policy_id)
        allowed: dict[str, tuple[str, ...]] = {
            "active": ("draft",),
            "lapsed": ("active",),
            "cancelled": ("draft", "active"),
        }
        if policy["status"] not in allowed[to_status]:
            raise StateError(
                f"policy {policy_id} is {policy['status']}; cannot move to {to_status}"
            )
        if to_status == "active":
            clash = conn.execute(
                "SELECT id FROM insurance_policies WHERE cover_type = ? AND status = 'active'"
                " AND id != ? AND starts_on <= ? AND ends_on >= ?",
                (policy["cover_type"], policy_id, policy["ends_on"], policy["starts_on"]),
            ).fetchall()
            for row in clash:
                if int(row[0]) != (policy["supersedes_id"] or -1):
                    raise RuleError(
                        f"active policy {int(row[0])} already covers {policy['cover_type']}"
                        " in that period"
                    )
                old = helpers.get_row(conn, "insurance_policies", int(row[0]))
                history.remember(conn, "insurance_policies", old, day)
                helpers.update_fields(conn, "insurance_policies", int(row[0]), status="superseded")
        if to_status == "lapsed" and day <= date.fromisoformat(str(policy["ends_on"])) and not note:
            raise RuleError("a policy lapses after its end date; add a note to lapse it early")
        if to_status == "cancelled":
            open_claims = helpers.row_count(
                conn,
                "insurance_claims WHERE policy_id = ?"
                " AND status IN ('reported', 'under_review', 'approved')",
                (policy_id,),
            )
            if open_claims:
                raise RuleError(f"{open_claims} open claim(s) block cancelling this policy")
        history.remember(conn, "insurance_policies", policy, day)
        conn.execute(
            "UPDATE insurance_policies SET status = ?,"
            " note = CASE WHEN ? != '' THEN ? ELSE note END, updated_at = ? WHERE id = ?",
            (to_status, note, note, helpers.now_iso(), policy_id),
        )
        helpers.audit(
            conn,
            actor,
            f"insurance.policy.{to_status}",
            "insurance_policies",
            policy_id,
            note[:120],
        )
        return policy_detail(conn, policy_id, as_of=day)


list_policies = listing.detail_lister(
    "insurance_policies|ends_on, id|status:str? cover_type:str? as_of:object",
    policy_detail,
    ("day;choice:status;choice:cover_type", POLICY_STATUSES, COVER_TYPES),
)


def _in_force(policy: Record, policies: list[Record], day: date) -> bool:
    """Whether the policy covers this day.

    A renewal is activated before it starts. Until its first day the policy it
    replaces still covers, and the renewal doesn't count yet.
    """
    if not str(policy["starts_on"]) <= day.isoformat() <= str(policy["ends_on"]):
        return False
    if policy["status"] == "active":
        return True
    return policy["status"] == "superseded" and any(
        later["supersedes_id"] == policy["id"]
        and later["status"] == "active"
        and str(later["starts_on"]) > day.isoformat()
        for later in policies
    )


def claim_detail(conn: Conn, claim_id: int, *, as_of: date | None = None) -> Record:
    claim = helpers.row_dict(helpers.get_row(conn, "insurance_claims", claim_id))
    day = as_of or date.today()
    policy = helpers.get_row(conn, "insurance_policies", int(claim["policy_id"]))
    claim["cover_type"] = str(policy["cover_type"])
    claim["below_excess"] = int(claim["amount_claimed_cents"]) <= int(policy["excess_cents"])
    _present_claim_as_of(conn, claim, day)
    claim["age_days"] = (day - date.fromisoformat(str(claim["reported_on"]))).days
    claim["stale"] = bool(claim["open"] and claim["age_days"] > 30)
    return claim


def add_claim(
    store: Store,
    actor: str,
    *,
    policy_id: int,
    claim_ref: str,
    title: str,
    incident_on: object,
    amount_claimed_cents: int,
    reported_on: object = None,
    handler_staff_id: int | None = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    claim_ref = validation.require_text(claim_ref, "claim_ref", max_len=80).upper()
    title = validation.require_text(title, "title")
    incident = validation.require_not_future(
        validation.parse_date(incident_on, "incident_on"), "incident_on"
    )
    reported = (
        validation.require_not_future(
            validation.parse_date(reported_on, "reported_on"), "reported_on"
        )
        if reported_on is not None
        else date.today()
    )
    if reported < incident:
        raise ValidationError("reported_on cannot precede incident_on")
    amount_claimed_cents = validation.require_int(
        amount_claimed_cents, "amount_claimed_cents", 1, 1_000_000_000
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        policy = helpers.get_row(conn, "insurance_policies", policy_id)
        if policy["status"] in ("draft", "cancelled"):
            raise StateError(f"policy {policy_id} is {policy['status']}; cannot claim on it")
        if not (str(policy["starts_on"]) <= incident.isoformat() <= str(policy["ends_on"])):
            raise RuleError("incident date falls outside the policy period")
        if handler_staff_id is not None:
            helpers.active_staff(conn, handler_staff_id)
        if (
            conn.execute(
                "SELECT id FROM insurance_claims WHERE policy_id = ? AND claim_ref = ?",
                (policy_id, claim_ref),
            ).fetchone()
            is not None
        ):
            raise RuleError(f"claim reference {claim_ref} already exists on this policy")
        claim_id = helpers.insert_audited(
            conn,
            actor,
            "insurance_claims",
            "insurance.claim.add",
            policy_id=policy_id,
            claim_ref=claim_ref,
            title=title,
            incident_on=incident,
            reported_on=reported,
            amount_claimed_cents=amount_claimed_cents,
            handler_staff_id=handler_staff_id,
            note=note,
            audit_detail=claim_ref,
        )
        return claim_detail(conn, claim_id, as_of=reported)


def transition_claim(
    store: Store,
    actor: str,
    claim_id: int,
    *,
    to_status: str,
    on: object = None,
    decision_note: str = "",
    amount_settled_cents: int | None = None,
) -> Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor,
        to_status,
        ("under_review", "approved", "declined", "settled", "withdrawn"),
        on,
        "to_status/on",
    )
    day = validation.require_not_future(day, "on")
    decision_note = validation.optional_text(decision_note, "decision_note")
    if to_status in ("approved", "declined") and not decision_note:
        raise ValidationError(f"marking a claim {to_status} needs a decision note")
    if amount_settled_cents is not None:
        amount_settled_cents = validation.require_int(
            amount_settled_cents, "amount_settled_cents", 0, 1_000_000_000
        )
    allowed: dict[str, tuple[str, ...]] = {
        "under_review": ("reported",),
        "approved": ("reported", "under_review"),
        "declined": ("reported", "under_review"),
        "settled": ("approved", "under_review"),
        "withdrawn": ("reported", "under_review", "approved"),
    }
    with store.write() as conn:
        claim = helpers.get_row(conn, "insurance_claims", claim_id)
        if claim["status"] not in allowed[to_status]:
            raise StateError(f"claim {claim_id} is {claim['status']}; cannot move to {to_status}")
        if day < date.fromisoformat(str(claim["reported_on"])):
            raise ValidationError("transition date cannot precede the report date")
        if to_status == "settled":
            if amount_settled_cents is None:
                raise ValidationError("settling a claim needs amount_settled_cents")
            policy = helpers.get_row(conn, "insurance_policies", int(claim["policy_id"]))
            coverage = int(policy["coverage_cents"])
            if coverage and amount_settled_cents > coverage:
                raise RuleError("settled amount exceeds the policy coverage limit")
        history.remember(conn, "insurance_claims", claim, day)
        helpers.update_fields(
            conn,
            "insurance_claims",
            claim_id,
            status=to_status,
            decision_note=helpers.keep_empty(decision_note),
            amount_settled_cents=helpers.keep_none(
                amount_settled_cents if to_status == "settled" else None
            ),
            settled_on=helpers.keep_unless(day.isoformat(), to_status, "settled"),
        )
        helpers.audit(
            conn,
            actor,
            f"insurance.claim.{to_status}",
            "insurance_claims",
            claim_id,
            decision_note[:120],
        )
        return claim_detail(conn, claim_id, as_of=day)


list_claims = listing.detail_lister(
    "insurance_claims|reported_on, id|status:str? policy_id:int? as_of:object",
    claim_detail,
    ("day;choice:status;eq:policy_id", CLAIM_STATUSES),
)


def _insurance_report_body(store: Store, day: date) -> Record:
    policies = list_policies(store, as_of=day)
    claims = [
        claim
        for claim in list_claims(store, as_of=day)
        if date.fromisoformat(str(claim["reported_on"])) <= day
    ]
    active = [p for p in policies if _in_force(p, policies, day)]
    active_cover = {str(p["cover_type"]) for p in active}
    gaps = [cover for cover in EXPECTED_COVER if cover not in active_cover]
    open_claims = [c for c in claims if c["open"]]
    return {
        "as_of": day.isoformat(),
        "totals": {
            "policies": len(policies),
            "active_policies": len(active),
            "draft_policies": sum(1 for p in policies if p["status"] == "draft"),
            **helpers.flag_totals(policies, "renewal_due expired_but_active"),
            "coverage_gaps": len(gaps),
            "active_premium_cents": sum(int(p["premium_cents"]) for p in active),
            "open_claims": len(open_claims),
            "stale_claims": sum(1 for c in open_claims if c["stale"]),
            "below_excess_open_claims": sum(1 for c in open_claims if c["below_excess"]),
            "claimed_cents": sum(int(c["amount_claimed_cents"]) for c in claims),
            "settled_cents": sum(int(c["amount_settled_cents"] or 0) for c in claims),
        },
        "coverage_gaps": gaps,
        "renewal_due": [p for p in policies if p["renewal_due"]],
        "expired_but_active": [p for p in policies if p["expired_but_active"]],
        "stale_claims": [c for c in open_claims if c["stale"]],
        "open_claims": open_claims,
        "policies": policies,
    }


insurance_report = listing.report_maker(_insurance_report_body)
