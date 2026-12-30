"""Volunteer recruitment campaigns, interviews and checks.

The volunteer pipeline (applicant to active) already exists; this
module adds the front door: campaigns with targets, applications
tied to a campaign, structured interviews whose outcome gates any
offer, and reference/identity checks that must be verified and
current before an offer is accepted. Accepting an application
moves a brand-new volunteer into screening, so the two pipelines
stay in step instead of drifting apart in spreadsheets.
"""

from datetime import date

from . import entries, helpers, listing, validation, volunteers
from .errors import RuleError, StateError
from .store import Store

CAMPAIGN_CHANNELS = ("community", "university", "partner", "online", "word_of_mouth", "other")
CAMPAIGN_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("open", "cancelled"),
    "open": ("closed", "cancelled"),
    "closed": (),
    "cancelled": (),
}
APPLICATION_STAGES = tuple(
    "applied screening interview offered accepted rejected withdrawn".split()
)
STAGE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "applied": ("screening", "rejected", "withdrawn"),
    "screening": ("interview", "rejected", "withdrawn"),
    "interview": ("offered", "rejected", "withdrawn"),
    "offered": ("accepted", "rejected", "withdrawn"),
    "accepted": (),
    "rejected": (),
    "withdrawn": (),
}
OPEN_STAGES = ("applied", "screening", "interview", "offered")
INTERVIEW_OUTCOMES = ("recommend", "reserve", "not_recommended")
CHECK_KINDS = ("reference", "identity", "eligibility", "confidentiality_agreement")
# Checks that must be verified and current before acceptance.
REQUIRED_CHECKS = ("reference", "identity")


def campaign_detail(conn: entries.Conn, campaign_id: int) -> entries.Record:
    campaign = helpers.row_dict(helpers.get_row(conn, "recruitment_campaigns", campaign_id))
    counts = helpers.group_counts(
        conn, "stage", "recruitment_applications WHERE campaign_id = ?", (campaign_id,)
    )
    campaign["applications_by_stage"] = counts
    campaign["applications"] = sum(counts.values())
    campaign["accepted"] = counts.get("accepted", 0)
    campaign["target_progress_pct"] = (
        round(100 * campaign["accepted"] / int(campaign["target_recruits"]), 1)
        if campaign["target_recruits"]
        else None
    )
    return campaign


def create_campaign(
    store: Store,
    actor: str,
    *,
    title: str,
    role_title: str = "",
    issue_area: str = "other",
    channel: str = "community",
    target_recruits: int = 1,
    starts_on: object = None,
    ends_on: object = None,
    owner_staff_id: int | None = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    role_title = validation.optional_text(role_title, "role_title")
    issue_area = validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
    channel = validation.require_choice(channel, "channel", CAMPAIGN_CHANNELS)
    target_recruits = validation.require_int(
        target_recruits, "target_recruits", minimum=1, maximum=1000
    )
    starts = validation.parse_date(starts_on, "starts_on") if starts_on is not None else None
    ends = validation.parse_date(ends_on, "ends_on") if ends_on is not None else None
    if starts and ends and ends < starts:
        raise RuleError("ends_on cannot be before starts_on")
    with store.write() as conn:
        if owner_staff_id is not None:
            owner = helpers.get_row(conn, "staff", owner_staff_id)
            if not owner["active"]:
                raise RuleError(f"owner {owner_staff_id} is inactive")
        campaign_id = helpers.insert_fields(
            conn,
            "recruitment_campaigns",
            "title role_title issue_area channel target_recruits starts_on ends_on owner_staff_id",
            (
                title,
                role_title,
                issue_area,
                channel,
                target_recruits,
                entries.iso_or_none(starts),
                entries.iso_or_none(ends),
                owner_staff_id,
            ),
        )
        helpers.audit(
            conn, actor, "recruitment.campaign_create", "recruitment_campaigns", campaign_id, title
        )
        return campaign_detail(conn, campaign_id)


def transition_campaign(
    store: Store, actor: str, campaign_id: int, *, to_status: str
) -> entries.Record:
    actor, to_status = helpers.actor_choice(
        actor, to_status, "to_status", tuple(CAMPAIGN_TRANSITIONS)
    )
    with store.write() as conn:
        campaign = helpers.get_row(conn, "recruitment_campaigns", campaign_id)
        if to_status not in CAMPAIGN_TRANSITIONS[str(campaign["status"])]:
            raise StateError(
                f"campaign {campaign_id} cannot move {campaign['status']} -> {to_status}"
            )
        if to_status == "closed":
            placeholders = ", ".join("?" for _ in OPEN_STAGES)
            open_apps = helpers.row_count(
                conn,
                f"recruitment_applications WHERE campaign_id = ? AND stage IN ({placeholders})",
                (campaign_id, *OPEN_STAGES),
            )
            if open_apps:
                raise RuleError(
                    f"campaign has {open_apps} undecided application(s); decide before closing"
                )
        helpers.update_fields(conn, "recruitment_campaigns", campaign_id, "status", (to_status,))
        helpers.audit(
            conn,
            actor,
            "recruitment.campaign_transition",
            "recruitment_campaigns",
            campaign_id,
            to_status,
        )
        return campaign_detail(conn, campaign_id)


list_campaigns = listing.detail_lister(
    "recruitment_campaigns|id|status:str?",
    campaign_detail,
    (("choice", "status", "status", tuple(CAMPAIGN_TRANSITIONS)),),
)


def add_application(
    store: Store,
    actor: str,
    *,
    campaign_id: int,
    volunteer_id: int,
    applied_on: object = None,
    source: str = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, applied_on, "applied_on")
    validation.require_not_future(day, "applied_on")
    source = validation.optional_text(source, "source", max_len=200)
    with store.write() as conn:
        campaign = helpers.get_row(conn, "recruitment_campaigns", campaign_id)
        if campaign["status"] != "open":
            raise StateError(f"campaign {campaign_id} is {campaign['status']}, not open")
        volunteer = helpers.get_row(conn, "volunteers", volunteer_id)
        if volunteer["status"] in ("rejected", "exited"):
            raise RuleError(f"volunteer {volunteer_id} is {volunteer['status']}")
        if campaign["starts_on"] and day.isoformat() < campaign["starts_on"]:
            raise RuleError(f"application predates campaign start {campaign['starts_on']}")
        if campaign["ends_on"] and day.isoformat() > campaign["ends_on"]:
            raise RuleError(f"application is after campaign end {campaign['ends_on']}")
        existing = conn.execute(
            "SELECT id FROM recruitment_applications WHERE campaign_id = ? AND volunteer_id = ?",
            (campaign_id, volunteer_id),
        ).fetchone()
        if existing:
            raise RuleError(f"volunteer {volunteer_id} already applied to campaign {campaign_id}")
        application_id = helpers.insert_fields(
            conn,
            "recruitment_applications",
            "campaign_id volunteer_id applied_on stage_changed_on source",
            (campaign_id, volunteer_id, day.isoformat(), day.isoformat(), source),
        )
        helpers.audit(
            conn,
            actor,
            "recruitment.application_add",
            "recruitment_applications",
            application_id,
            f"volunteer={volunteer_id}",
        )
        return helpers.row_dict(helpers.get_row(conn, "recruitment_applications", application_id))


def _verified_current_checks(conn: entries.Conn, volunteer_id: int, as_of: date) -> dict[str, bool]:
    result: dict[str, bool] = {}
    for kind in REQUIRED_CHECKS:
        result[kind] = (
            helpers.row_count(
                conn,
                "volunteer_checks WHERE volunteer_id = ? AND kind = ?"
                " AND status = 'verified' AND (expires_on IS NULL OR expires_on >= ?)",
                (volunteer_id, kind, as_of.isoformat()),
            )
            > 0
        )
    return result


def transition_application(
    store: Store,
    actor: str,
    application_id: int,
    *,
    to_stage: str,
    on: object = None,
    note: str = "",
) -> entries.Record:
    actor, to_stage, day, note = helpers.transition_inputs(
        actor, to_stage, APPLICATION_STAGES, on, note, "to_stage/on/note"
    )
    validation.require_not_future(day, "on")
    with store.write() as conn:
        application = helpers.get_row(conn, "recruitment_applications", application_id)
        if to_stage not in STAGE_TRANSITIONS[str(application["stage"])]:
            raise StateError(
                f"application {application_id} cannot move {application['stage']} -> {to_stage}"
            )
        if day.isoformat() < application["stage_changed_on"]:
            raise RuleError("stage change cannot predate the previous stage change")
        if to_stage == "offered":
            interview = conn.execute(
                "SELECT id FROM volunteer_interviews WHERE application_id = ?"
                " AND status = 'completed' AND outcome IN ('recommend', 'reserve')",
                (application_id,),
            ).fetchone()
            if not interview:
                raise RuleError(
                    "an offer requires a completed interview recommending the applicant"
                )
        if to_stage == "accepted":
            checks = _verified_current_checks(conn, int(application["volunteer_id"]), day)
            missing = [kind for kind, ok in checks.items() if not ok]
            if missing:
                raise RuleError(
                    "acceptance requires verified, current checks: " + ", ".join(missing)
                )
        helpers.update_fields(
            conn,
            "recruitment_applications",
            application_id,
            "stage stage_changed_on note",
            (to_stage, day.isoformat(), note or application["note"]),
        )
        helpers.audit(
            conn,
            actor,
            "recruitment.application_transition",
            "recruitment_applications",
            application_id,
            to_stage,
        )
        if to_stage == "accepted":
            volunteer = helpers.get_row(conn, "volunteers", int(application["volunteer_id"]))
            if volunteer["status"] == "applicant":
                volunteers.transition_volunteer(
                    store,
                    actor,
                    int(application["volunteer_id"]),
                    to_status="screening",
                    on=day,
                    reason="recruitment application accepted",
                )
        return helpers.row_dict(helpers.get_row(conn, "recruitment_applications", application_id))


def list_applications(
    store: Store,
    *,
    campaign_id: int | None = None,
    stage: entries.OptText = None,
    as_of: object = None,
    stale_target_days: int | None = None,
) -> list[entries.Record]:
    """Applications with aging; stale is judged only by the clinic target.

    ``stale_target_days`` is the clinic's own choice with no external
    source. Omitted, an open application's ``stale`` is None (not
    assessed), never judged against an invented number.
    """
    if stale_target_days is not None:
        stale_target_days = validation.require_int(
            stale_target_days, "stale_target_days", minimum=0, maximum=3650
        )
    apps = listing.row_list(
        store,
        "recruitment_applications a JOIN volunteers v ON v.id = a.volunteer_id|a.applied_on, a.id",
        "a.*, v.full_name AS volunteer_name",
        (
            ("day", as_of),
            ("parent", "a.campaign_id", campaign_id, "recruitment_campaigns"),
            ("choice", "a.stage", stage, APPLICATION_STAGES, "stage"),
        ),
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    for app in apps:
        app["days_in_stage"] = entries.days_since(app, "stage_changed_on", day)
        app["stale"] = (
            None
            if app["stage"] in OPEN_STAGES and stale_target_days is None
            else bool(
                app["stage"] in OPEN_STAGES
                and stale_target_days is not None
                and app["days_in_stage"] > stale_target_days
            )
        )
    return apps


def schedule_interview(
    store: Store,
    actor: str,
    *,
    application_id: int,
    scheduled_on: object,
    interviewer_staff_id: int | None = None,
    mode: str = "in_person",
) -> entries.Record:
    actor, day = helpers.actor_date(actor, scheduled_on, "scheduled_on")
    mode = validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    with store.write() as conn:
        application = helpers.get_row(conn, "recruitment_applications", application_id)
        if application["stage"] not in ("screening", "interview"):
            raise StateError(
                f"application {application_id} is at {application['stage']};"
                " interviews happen at screening/interview"
            )
        if interviewer_staff_id is not None:
            interviewer = helpers.get_row(conn, "staff", interviewer_staff_id)
            if not interviewer["active"]:
                raise RuleError(f"interviewer {interviewer_staff_id} is inactive")
        clash = conn.execute(
            "SELECT id FROM volunteer_interviews WHERE application_id = ? AND scheduled_on = ?"
            " AND status = 'scheduled'",
            (application_id, day.isoformat()),
        ).fetchone()
        if clash:
            raise RuleError(f"application {application_id} already has an interview that day")
        interview_id = helpers.insert_fields(
            conn,
            "volunteer_interviews",
            "application_id interviewer_staff_id scheduled_on mode",
            (application_id, interviewer_staff_id, day.isoformat(), mode),
        )
        helpers.audit(
            conn,
            actor,
            "recruitment.interview_schedule",
            "volunteer_interviews",
            interview_id,
            day.isoformat(),
        )
        return helpers.row_dict(helpers.get_row(conn, "volunteer_interviews", interview_id))


def complete_interview(
    store: Store,
    actor: str,
    interview_id: int,
    *,
    outcome: str,
    motivation: int,
    availability: int,
    communication: int,
    note: str = "",
) -> entries.Record:
    actor, outcome = helpers.actor_choice(actor, outcome, "outcome", INTERVIEW_OUTCOMES)
    scores = {
        "motivation": validation.require_int(motivation, "motivation", minimum=1, maximum=5),
        "availability": validation.require_int(availability, "availability", minimum=1, maximum=5),
        "communication": validation.require_int(
            communication, "communication", minimum=1, maximum=5
        ),
    }
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        interview = helpers.get_row(conn, "volunteer_interviews", interview_id)
        if interview["status"] != "scheduled":
            raise StateError(f"interview {interview_id} is already {interview['status']}")
        validation.require_not_future(
            validation.parse_date(interview["scheduled_on"], "scheduled_on"), "scheduled_on"
        )
        helpers.update_fields(
            conn,
            "volunteer_interviews",
            interview_id,
            "status motivation availability communication outcome note",
            (
                "completed",
                scores["motivation"],
                scores["availability"],
                scores["communication"],
                outcome,
                note,
            ),
        )
        helpers.audit(
            conn,
            actor,
            "recruitment.interview_complete",
            "volunteer_interviews",
            interview_id,
            outcome,
        )
        application = helpers.get_row(
            conn, "recruitment_applications", int(interview["application_id"])
        )
        if application["stage"] == "screening":
            helpers.update_fields(
                conn,
                "recruitment_applications",
                application["id"],
                "stage stage_changed_on",
                ("interview", interview["scheduled_on"]),
            )
        result = helpers.row_dict(helpers.get_row(conn, "volunteer_interviews", interview_id))
        result["average_score"] = round(sum(scores.values()) / 3, 2)
        return result


def transition_interview(
    store: Store, actor: str, interview_id: int, *, to_status: str
) -> entries.Record:
    actor, to_status = helpers.actor_choice(actor, to_status, "to_status", ("no_show", "cancelled"))
    with store.write() as conn:
        interview = helpers.get_row(conn, "volunteer_interviews", interview_id)
        if interview["status"] != "scheduled":
            raise StateError(f"interview {interview_id} is already {interview['status']}")
        if to_status == "no_show":
            validation.require_not_future(
                validation.parse_date(interview["scheduled_on"], "scheduled_on"), "scheduled_on"
            )
        helpers.update_fields(conn, "volunteer_interviews", interview_id, "status", (to_status,))
        helpers.audit(
            conn,
            actor,
            "recruitment.interview_transition",
            "volunteer_interviews",
            interview_id,
            to_status,
        )
        return helpers.row_dict(helpers.get_row(conn, "volunteer_interviews", interview_id))


list_interviews = listing.row_lister(
    "volunteer_interviews|scheduled_on, id|application_id:int? status:str?",
    "*",
    (
        ("parent", "application_id", "application_id", "recruitment_applications"),
        ("choice", "status", "status", ("scheduled", "completed", "no_show", "cancelled")),
    ),
)
