"""Client feedback surveys, anonymised by construction.

Responses carry no person, intake or matter reference: there is no
column to join back to a client. An optional invitation token is
stored only as a SHA-256 hash so the same paper form cannot be
counted twice, while the token itself never lands in the database.
Reports aggregate ratings and suppress any breakdown cell with
fewer than the threshold of responses, the same small-cell rule
the funder report uses, so a lone respondent in a rare language
cannot be singled out. Free-text comments are stored for staff
review but never included in aggregate reports.
"""

import csv
import hashlib
import io
import os

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

SURVEY_STATUSES = validation.DRAFT_OPEN_CLOSED
RATING_FIELDS = ("overall", "access", "communication", "respect")


def _rating(value: object, field: str, *, required: bool) -> int | None:
    if value is None:
        if required:
            raise ValidationError(f"{field} rating is required (1-5)")
        return None
    return validation.require_int(value, field, minimum=1, maximum=5)


def survey_detail(store: Store, survey_id: int) -> entries.Record:
    survey = helpers.row_dict(helpers.get_row(store.conn, "feedback_surveys", survey_id))
    survey["response_count"] = helpers.row_count(
        store.conn, "feedback_responses WHERE survey_id = ?", (survey_id,)
    )
    target = int(survey["response_target"])
    survey["target_percent"] = round(100 * survey["response_count"] / target, 1) if target else None
    helpers.add_names(store.conn, survey, "programme_name=programmes:programme_id?")
    return survey


def create_survey(
    store: Store,
    actor: str,
    *,
    title: str,
    programme_id: int | None = None,
    issue_area: entries.OptText = None,
    opens_on: object = None,
    closes_on: object = None,
    response_target: int = 0,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    title = validation.require_text(title, "title")
    if issue_area is not None:
        issue_area = validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
    opens = validation.parse_date(opens_on, "opens_on") if opens_on is not None else None
    closes = validation.parse_date(closes_on, "closes_on") if closes_on is not None else None
    if opens and closes and closes < opens:
        raise ValidationError("closes_on cannot be before opens_on")
    response_target = validation.require_int(
        response_target, "response_target", minimum=0, maximum=1_000_000
    )
    with store.write() as conn:
        helpers.check_ref(conn, "programmes", programme_id)
        survey_id = helpers.insert_audited(
            conn,
            actor,
            "feedback_surveys",
            "feedback.survey_add",
            title=title,
            programme_id=programme_id,
            issue_area=issue_area,
            opens_on=entries.iso_or_none(opens),
            closes_on=entries.iso_or_none(closes),
            response_target=response_target,
            audit_detail=title,
        )
        return survey_detail(store, survey_id)


list_surveys = listing.detail_lister(
    "feedback_surveys|id|status:str?",
    survey_detail,
    ("choice:status", SURVEY_STATUSES),
    detail_store=True,
)


def get_survey(store: Store, survey_id: int) -> entries.Record:
    return survey_detail(store, survey_id)


def transition_survey(
    store: Store, actor: str, survey_id: int, *, to_status: str, on: object = None
) -> entries.Record:
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, SURVEY_STATUSES, on, "to_status/on"
    )
    validation.require_not_future(day, "on")
    allowed = helpers.transitions("draft>open,closed;open>closed;closed>")
    with store.write() as conn:
        survey = helpers.get_row(conn, "feedback_surveys", survey_id)
        helpers.check_transition(survey["status"], allowed, to_status, f"survey {survey_id}")
        opens = survey["opens_on"]
        closes = survey["closes_on"]
        if to_status == "open":
            opens = opens or day.isoformat()
            if closes and closes < opens:
                raise ValidationError("closes_on cannot be before opens_on")
        if to_status == "closed":
            closes = closes or day.isoformat()
        helpers.update_audited(
            conn,
            actor,
            "feedback_surveys",
            survey_id,
            "feedback.survey_transition",
            status=to_status,
            opens_on=opens,
            closes_on=closes,
            audit_detail=f"{survey['status']}->{to_status}",
        )
        return survey_detail(store, survey_id)


def _token_hash(token: object) -> entries.OptText:
    if token is None or token == "":
        return None
    text = validation.require_text(token, "token", max_len=200)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def add_response(
    store: Store,
    actor: str,
    survey_id: int,
    *,
    submitted_on: object,
    overall: int,
    access: int | None = None,
    communication: int | None = None,
    respect: int | None = None,
    would_recommend: bool | None = None,
    channel: str = "paper",
    language: str = "en",
    issue_area: entries.OptText = None,
    token: entries.OptText = None,
    comment: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    submitted = validation.require_not_future(
        validation.parse_date(submitted_on, "submitted_on"), "submitted_on"
    )
    ratings = {
        "overall": _rating(overall, "overall", required=True),
        "access": _rating(access, "access", required=False),
        "communication": _rating(communication, "communication", required=False),
        "respect": _rating(respect, "respect", required=False),
    }
    if would_recommend is not None and not isinstance(would_recommend, bool):
        raise ValidationError("would_recommend must be true or false")
    channel = validation.require_choice(channel, "channel", validation.FEEDBACK_CHANNELS)
    language = validation.require_language(language)
    if issue_area is not None:
        issue_area = validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
    comment = validation.optional_text(comment, "comment", max_len=2000)
    token_hash = _token_hash(token)
    with store.write() as conn:
        survey = helpers.get_row(conn, "feedback_surveys", survey_id)
        if survey["status"] != "open":
            raise StateError(f"survey {survey_id} is {survey['status']}; responses are closed")
        if survey["opens_on"] and submitted.isoformat() < survey["opens_on"]:
            raise ValidationError("submitted_on cannot be before the survey opens_on")
        if survey["closes_on"] and submitted.isoformat() > survey["closes_on"]:
            raise ValidationError("submitted_on cannot be after the survey closes_on")
        if token_hash is not None:
            duplicate = helpers.first_row(
                conn,
                "SELECT id FROM feedback_responses WHERE survey_id = ? AND token_hash = ?",
                (survey_id, token_hash),
            )
            if duplicate:
                raise RuleError("this invitation token has already been counted")
        response_id = helpers.insert_created(
            conn,
            "feedback_responses",
            survey_id=survey_id,
            token_hash=token_hash,
            submitted_on=submitted.isoformat(),
            channel=channel,
            language=language,
            issue_area=issue_area or survey["issue_area"],
            overall=ratings["overall"],
            access=ratings["access"],
            communication=ratings["communication"],
            respect=ratings["respect"],
            would_recommend=None if would_recommend is None else int(would_recommend),
            comment=comment,
        )
        # Audit carries no rating or comment: aggregates only.
        helpers.audit(conn, actor, "feedback.response", "feedback_surveys", survey_id, channel)
        result = helpers.row_dict(helpers.get_row(conn, "feedback_responses", response_id))
        result.pop("token_hash", None)
        return result


def list_comments(store: Store, survey_id: int, *, limit: int = 100) -> list[entries.Record]:
    """Free-text comments for staff review; never in aggregate reports."""
    helpers.get_row(store.conn, "feedback_surveys", survey_id)
    limit = validation.require_int(limit, "limit", minimum=1, maximum=1000)
    return listing.row_list(
        store,
        "feedback_responses|submitted_on, id",
        "id, submitted_on, channel, language, issue_area, overall, comment",
        (("eq", "survey_id", survey_id), ("fixed", "comment != ''")),
        limit=limit,
    )


def _aggregate(rows: list[entries.Record]) -> entries.Record:
    result: entries.Record = {"responses": len(rows)}
    for field in RATING_FIELDS:
        values = [int(r[field]) for r in rows if r[field] is not None]
        result[f"{field}_average"] = round(sum(values) / len(values), 2) if values else None
        result[f"{field}_count"] = len(values)
    recommend = [r["would_recommend"] for r in rows if r["would_recommend"] is not None]
    result["would_recommend_percent"] = (
        round(100 * sum(int(v) for v in recommend) / len(recommend), 1) if recommend else None
    )
    result["overall_distribution"] = {
        str(score): sum(1 for r in rows if int(r["overall"]) == score) for score in range(1, 6)
    }
    return result


def _breakdown(rows: list[entries.Record], key: str, threshold: int) -> list[entries.Record]:
    groups: dict[str, list[entries.Record]] = {}
    for row in rows:
        value = row[key]
        if value is None:
            continue
        groups.setdefault(str(value), []).append(row)
    result = []
    for value in sorted(groups):
        group = groups[value]
        if len(group) < threshold:
            result.append({key: value, "responses": None, "suppressed": True})
        else:
            entry = _aggregate(group)
            entry[key] = value
            entry["suppressed"] = False
            result.append(entry)
    return result


def feedback_report(store: Store, survey_id: int, *, small_cell_threshold: int) -> entries.Record:
    """Aggregate satisfaction with small-cell suppression."""
    threshold = validation.require_int(
        small_cell_threshold, "small_cell_threshold", minimum=1, maximum=1000
    )
    survey = survey_detail(store, survey_id)
    rows = helpers.select_rows(
        store.conn, "feedback_responses WHERE survey_id = ? ORDER BY id", (survey_id,)
    )
    report = _aggregate(rows)
    report.update(
        {
            "survey_id": survey_id,
            "title": survey["title"],
            "status": survey["status"],
            "programme_name": survey["programme_name"],
            "response_target": survey["response_target"],
            "target_percent": survey["target_percent"],
            "small_cell_threshold": threshold,
            "by_issue_area": _breakdown(rows, "issue_area", threshold),
            "by_language": _breakdown(rows, "language", threshold),
            "by_channel": _breakdown(rows, "channel", threshold),
            "comments_recorded": sum(1 for r in rows if r["comment"]),
            "by_month": feedback_trend(store, survey_id),
        }
    )
    return report


def feedback_trend(store: Store, survey_id: int) -> list[entries.Record]:
    """Monthly response volume and overall average (no suppression:
    months are the survey's own timeline, counts shown as-is)."""
    helpers.get_row(store.conn, "feedback_surveys", survey_id)
    rows = helpers.query_dicts(
        store.conn,
        "SELECT substr(submitted_on, 1, 7) AS month, COUNT(*) AS responses,"
        " AVG(overall) AS overall_average,"
        " SUM(CASE WHEN would_recommend = 1 THEN 1 ELSE 0 END) AS recommend_yes,"
        " SUM(CASE WHEN would_recommend IS NOT NULL THEN 1 ELSE 0 END) AS recommend_n"
        " FROM feedback_responses WHERE survey_id = ?"
        " GROUP BY month ORDER BY month",
        (survey_id,),
    )
    for row in rows:
        row["overall_average"] = round(float(row["overall_average"]), 2)
        row["would_recommend_percent"] = (
            round(100 * int(row["recommend_yes"]) / int(row["recommend_n"]), 1)
            if row["recommend_n"]
            else None
        )
        del row["recommend_yes"], row["recommend_n"]
    return rows


def write_feedback_csv(
    store: Store, survey_id: int, path: str, *, small_cell_threshold: int
) -> entries.Record:
    """Write the aggregate report as CSV (0600, suppression preserved)."""
    report = feedback_report(store, survey_id, small_cell_threshold=small_cell_threshold)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["section", "key", "responses", "overall_average", "would_recommend_percent"])
    writer.writerow(
        [
            "overall",
            "all",
            report["responses"],
            report["overall_average"],
            report["would_recommend_percent"],
        ]
    )
    for section, key in (
        ("by_issue_area", "issue_area"),
        ("by_language", "language"),
        ("by_channel", "channel"),
    ):
        for row in report[section]:
            if row["suppressed"]:
                writer.writerow([section, row[key], "suppressed", "", ""])
            else:
                writer.writerow(
                    [
                        section,
                        row[key],
                        row["responses"],
                        row["overall_average"],
                        row["would_recommend_percent"],
                    ]
                )
    for row in feedback_trend(store, survey_id):
        writer.writerow(
            [
                "by_month",
                row["month"],
                row["responses"],
                row["overall_average"],
                row["would_recommend_percent"],
            ]
        )
    fd = helpers.open_private_file(path)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        handle.write(buffer.getvalue())
    return {"path": path, "survey_id": survey_id, "responses": report["responses"]}


def clone_survey(
    store: Store,
    actor: str,
    survey_id: int,
    *,
    title: str,
    opens_on: object = None,
    closes_on: object = None,
) -> entries.Record:
    """Copy a survey definition as a new draft (responses never copy)."""
    actor = helpers.require_actor(actor)
    title = validation.require_text(title, "title")
    source = helpers.get_row(store.conn, "feedback_surveys", survey_id)
    return create_survey(
        store,
        actor,
        title=title,
        programme_id=source["programme_id"],
        issue_area=source["issue_area"],
        opens_on=opens_on,
        closes_on=closes_on,
        response_target=int(source["response_target"]),
    )
