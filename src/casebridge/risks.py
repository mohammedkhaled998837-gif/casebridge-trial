"""Risk register: inherent and residual scores, mitigations, reviews.

Score is likelihood x impact on 1-5 scales. A risk cannot close while
mitigation actions are open, and overdue reviews/actions surface in
the register report for the board. Operational risks only.
"""

from datetime import date

from . import helpers, listing, validation
from .entries import Counts, OptText, Record
from .errors import StateError, ValidationError
from .store import Store

RISK_CATEGORIES = tuple(
    "operational financial compliance safeguarding people premises digital reputational".split()
)
RISK_STATUSES = ("open", "mitigating", "accepted", "closed")
ACTION_STATUSES = validation.OPEN_DONE_DROPPED


def _score(likelihood: int, impact: int) -> int:
    return likelihood * impact


def _band(score: int) -> str:
    return "low" if score <= 4 else "medium" if score <= 9 else "high" if score <= 15 else "extreme"


def _view(row: Record) -> Record:
    view = dict(row)
    inherent = _score(int(row["likelihood"]), int(row["impact"]))
    view.update(inherent_score=inherent, inherent_band=_band(inherent))
    if row["residual_likelihood"] is not None and row["residual_impact"] is not None:
        residual = _score(int(row["residual_likelihood"]), int(row["residual_impact"]))
        view.update(residual_score=residual, residual_band=_band(residual))
    else:
        view.update(residual_score=None, residual_band=None)
    return view


def add_risk(
    store: Store,
    actor: str,
    *,
    title: str,
    likelihood: int,
    impact: int,
    category: str = "operational",
    description: str = "",
    owner_staff_id: int | None = None,
    review_on: object = None,
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    category = validation.require_choice(category, "category", RISK_CATEGORIES)
    likelihood, impact = helpers.int_pair(likelihood, "likelihood", 1, 5, impact, "impact", 1, 5)
    review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    with store.write() as conn:
        helpers.check_ref(conn, "staff", owner_staff_id)
        risk_id = helpers.insert_fields(
            conn,
            "risks",
            title=title,
            category=category,
            description=validation.optional_text(description, "description"),
            likelihood=likelihood,
            impact=impact,
            owner_staff_id=owner_staff_id,
            review_on=review.isoformat() if review else None,
        )
        helpers.audit(
            conn, actor, "risk.add", "risks", risk_id, f"score {_score(likelihood, impact)}"
        )
        return _view(helpers.row_dict(helpers.get_row(conn, "risks", risk_id)))


def reassess_risk(
    store: Store,
    actor: str,
    risk_id: int,
    *,
    residual_likelihood: int,
    residual_impact: int,
    review_on: object = None,
    status: OptText = None,
) -> Record:
    actor = helpers.require_actor(actor)
    rl, ri = helpers.int_pair(
        residual_likelihood, "residual_likelihood", 1, 5, residual_impact, "residual_impact", 1, 5
    )
    review = validation.parse_date(review_on, "review_on") if review_on is not None else None
    if status is not None:
        validation.require_choice(status, "status", ("open", "mitigating", "accepted"))
    with store.write() as conn:
        risk = helpers.get_row(conn, "risks", risk_id)
        if risk["status"] == "closed":
            raise StateError(f"risk {risk_id} is closed")
        conn.execute(
            "UPDATE risks SET residual_likelihood = ?, residual_impact = ?,"
            " review_on = COALESCE(?, review_on), status = COALESCE(?, status),"
            " updated_at = ? WHERE id = ?",
            (rl, ri, review.isoformat() if review else None, status, helpers.now_iso(), risk_id),
        )
        helpers.audit(conn, actor, "risk.reassess", "risks", risk_id, f"residual {_score(rl, ri)}")
        return _view(helpers.row_dict(helpers.get_row(conn, "risks", risk_id)))


def close_risk(store: Store, actor: str, risk_id: int, *, note: str, on: object = None) -> Record:
    actor, note = helpers.actor_text(actor, note, "note", 1000)
    when = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        risk = helpers.get_row(conn, "risks", risk_id)
        if risk["status"] == "closed":
            raise StateError(f"risk {risk_id} is already closed")
        open_actions = helpers.row_count(
            conn, "risk_actions WHERE risk_id = ? AND status = 'open'", (risk_id,)
        )
        if open_actions:
            raise StateError(
                f"risk {risk_id} has {open_actions} open mitigation action(s); finish them first"
            )
        helpers.update_fields(
            conn, "risks", risk_id, status="closed", closed_on=when.isoformat(), closure_note=note
        )
        helpers.audit(conn, actor, "risk.close", "risks", risk_id)
        return _view(helpers.row_dict(helpers.get_row(conn, "risks", risk_id)))


def add_action(
    store: Store,
    actor: str,
    *,
    risk_id: int,
    title: str,
    owner_staff_id: int | None = None,
    due_on: object = None,
    note: str = "",
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    with store.write() as conn:
        risk = helpers.get_row(conn, "risks", risk_id)
        if risk["status"] == "closed":
            raise StateError(f"risk {risk_id} is closed")
        helpers.check_ref(conn, "staff", owner_staff_id)
        action_id = helpers.insert_fields(
            conn,
            "risk_actions",
            risk_id=risk_id,
            title=title,
            owner_staff_id=owner_staff_id,
            due_on=due.isoformat() if due else None,
            note=validation.optional_text(note, "note"),
        )
        if risk["status"] == "open":
            helpers.update_fields(conn, "risks", risk_id, status="mitigating")
        helpers.audit(conn, actor, "risk.action_add", "risk_actions", action_id, title)
        return helpers.row_dict(helpers.get_row(conn, "risk_actions", action_id))


def complete_action(
    store: Store,
    actor: str,
    action_id: int,
    *,
    status: str = "done",
    on: object = None,
    note: OptText = None,
) -> Record:
    actor = helpers.require_actor(actor)
    validation.require_choice(status, "status", ("done", "dropped"))
    when = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        action = helpers.get_row(conn, "risk_actions", action_id)
        if action["status"] != "open":
            raise StateError(f"risk action {action_id} is already {action['status']}")
        conn.execute(
            "UPDATE risk_actions SET status = ?, completed_on = ?,"
            " note = COALESCE(?, note), updated_at = ? WHERE id = ?",
            (
                status,
                when.isoformat(),
                validation.optional_text(note, "note") if note is not None else None,
                helpers.now_iso(),
                action_id,
            ),
        )
        helpers.audit(conn, actor, "risk.action_complete", "risk_actions", action_id, status)
        return helpers.row_dict(helpers.get_row(conn, "risk_actions", action_id))


def _derive_risk(entry: Record, _day: None) -> None:
    entry.update(_view(entry))


list_risks = listing.row_lister(
    "risks|likelihood * impact DESC, id|status:str? category:str?",
    "*",
    ("choice:status;choice:category", RISK_STATUSES, RISK_CATEGORIES),
    derive=_derive_risk,
)


def _present_risk_as_of(row: Record, when: date) -> Record | None:
    """The risk as it stood on ``when``; None once it had closed by then.

    A closure recorded after the report day had not happened yet on
    that day, so the risk still stands open in that day's report. A
    closure with no recorded day stays closed: its day is not invented.
    """
    closed_on = row["closed_on"]
    if row["status"] == "closed":
        if not closed_on or str(closed_on) <= when.isoformat():
            return None
        row = dict(row, status="open", closed_on=None, closure_note="")
    return _view(row)


def _risk_report_body(store: Store, when: date) -> Record:
    risks = [
        presented
        for r in store.conn.execute(
            "SELECT * FROM risks"
            " ORDER BY COALESCE(residual_likelihood * residual_impact, likelihood * impact) DESC"
        ).fetchall()
        if (presented := _present_risk_as_of(helpers.row_dict(r), when)) is not None
    ]
    bands: Counts = {}
    for risk in risks:
        band = str(risk["residual_band"] or risk["inherent_band"])
        bands[band] = bands.get(band, 0) + 1
    overdue_reviews = [
        r for r in risks if r["review_on"] and str(r["review_on"]) < when.isoformat()
    ]
    overdue_actions = []
    for action in helpers.rows_dict(
        store.conn.execute(
            "SELECT a.* FROM risk_actions a JOIN risks r ON r.id = a.risk_id"
            " WHERE a.due_on IS NOT NULL AND a.due_on < ?"
            " AND (r.status != 'closed' OR r.closed_on > ?)"
            " ORDER BY a.due_on",
            (when.isoformat(), when.isoformat()),
        ).fetchall()
    ):
        completed_on = action["completed_on"]
        if action["status"] == "open":
            overdue_actions.append(action)
        elif completed_on and str(completed_on) > when.isoformat():
            # Completed after the report day: still open and overdue then.
            overdue_actions.append(dict(action, status="open", completed_on=None))
    if not isinstance(when, date):  # pragma: no cover - parse_date guarantees
        raise ValidationError("as_of must be a date")
    return {
        "as_of": when.isoformat(),
        "open_risks": risks,
        "band_counts": bands,
        "overdue_reviews": overdue_reviews,
        "overdue_actions": overdue_actions,
    }


risk_report = listing.report_maker(_risk_report_body)
