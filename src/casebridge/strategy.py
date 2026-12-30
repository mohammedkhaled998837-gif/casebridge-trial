"""Strategic planning and KPI framework.

A plan holds objectives; objectives hold KPIs; KPIs hold periodic
measurements. Progress rolls up from objectives, and each KPI reports
its latest value against target in its own direction (higher or lower
is better), so a board pack is one report call. Service-level only.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audit_row
from .entries import Counts, OptText, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

PLAN_STATUSES = ("draft", "active", "completed", "archived")
OBJECTIVE_THEMES = ("access", "quality", "people", "finance", "partnerships", "digital")
OBJECTIVE_STATUSES = ("not_started", "on_track", "at_risk", "achieved", "dropped")
KPI_DIRECTIONS = ("higher", "lower")
KPI_FREQUENCIES = ("monthly", "quarterly", "annual")


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field} must be a number")
    return float(value)


def create_plan(
    store: Store,
    actor: str,
    *,
    title: str,
    period_start: object,
    period_end: object,
    mission: str = "",
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title", 200)
    start, end = helpers.date_pair(period_start, "period_start", period_end, "period_end")
    if end <= start:
        raise ValidationError("period_end must be after period_start")
    with store.write() as conn:
        plan_id = helpers.insert_fields(
            conn,
            "strategic_plans",
            title=title,
            period_start=start.isoformat(),
            period_end=end.isoformat(),
            mission=validation.optional_text(mission, "mission"),
        )
        return audit_row(conn, actor, "strategy.plan_create", "strategic_plans", plan_id, title)


def transition_plan(
    store: Store, actor: str, plan_id: int, status: str, *, on: object = None
) -> Record:
    actor, status = helpers.actor_choice(actor, status, "status", PLAN_STATUSES)
    when = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(when, "on")
    allowed = {
        "draft": ("active", "archived"),
        "active": ("completed", "archived"),
        "completed": ("archived",),
        "archived": (),
    }
    with store.write() as conn:
        plan = helpers.get_row(conn, "strategic_plans", plan_id)
        if status not in allowed[str(plan["status"])]:
            raise StateError(f"plan {plan_id} cannot move {plan['status']} -> {status}")
        if status == "active":
            other = conn.execute(
                "SELECT id FROM strategic_plans WHERE status = 'active' AND id != ?", (plan_id,)
            ).fetchone()
            if other:
                raise RuleError(f"plan {other['id']} is already active; complete it first")
            objectives = helpers.row_count(
                conn, "strategic_objectives WHERE plan_id = ?", (plan_id,)
            )
            if not objectives:
                raise RuleError("a plan needs at least one objective before activation")
        conn.execute(
            "UPDATE strategic_plans SET status = ?, approved_on = CASE WHEN ? = 'active'"
            " THEN ? ELSE approved_on END, updated_at = ? WHERE id = ?",
            (status, status, when.isoformat(), helpers.now_iso(), plan_id),
        )
        return audit_row(
            conn, actor, "strategy.plan_transition", "strategic_plans", plan_id, status
        )


list_plans = listing.row_lister(
    "strategic_plans|period_start|status:str?", "*", ("choice:status", PLAN_STATUSES)
)


def add_objective(
    store: Store,
    actor: str,
    *,
    plan_id: int,
    title: str,
    theme: str = "access",
    owner_staff_id: int | None = None,
    due_on: object = None,
    note: str = "",
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    theme = validation.require_choice(theme, "theme", OBJECTIVE_THEMES)
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    with store.write() as conn:
        plan = helpers.get_row(conn, "strategic_plans", plan_id)
        if plan["status"] in ("completed", "archived"):
            raise StateError(f"plan {plan_id} is {plan['status']}; objectives are closed")
        helpers.check_ref(conn, "staff", owner_staff_id)
        objective_id = helpers.insert_fields(
            conn,
            "strategic_objectives",
            plan_id=plan_id,
            title=title,
            theme=theme,
            owner_staff_id=owner_staff_id,
            due_on=due.isoformat() if due else None,
            note=validation.optional_text(note, "note"),
        )
        return audit_row(
            conn, actor, "strategy.objective_add", "strategic_objectives", objective_id, theme
        )


def update_objective(
    store: Store,
    actor: str,
    objective_id: int,
    *,
    status: OptText = None,
    progress_pct: int | None = None,
    note: OptText = None,
) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        objective = helpers.get_row(conn, "strategic_objectives", objective_id)
        new_status = (
            validation.require_choice(status, "status", OBJECTIVE_STATUSES)
            if status is not None
            else str(objective["status"])
        )
        new_progress = (
            validation.require_int(progress_pct, "progress_pct", minimum=0, maximum=100)
            if progress_pct is not None
            else int(objective["progress_pct"])
        )
        if new_status == "achieved":
            new_progress = 100
        if new_progress == 100 and new_status not in ("achieved", "dropped"):
            raise RuleError("100% progress means achieved; set status achieved")
        helpers.update_fields(
            conn,
            "strategic_objectives",
            objective_id,
            status=new_status,
            progress_pct=new_progress,
            note=helpers.keep_none(
                validation.optional_text(note, "note") if note is not None else None
            ),
        )
        helpers.audit(
            conn,
            actor,
            "strategy.objective_update",
            "strategic_objectives",
            objective_id,
            f"{new_status} {new_progress}%",
        )
        return helpers.row_dict(helpers.get_row(conn, "strategic_objectives", objective_id))


def add_kpi(
    store: Store,
    actor: str,
    *,
    name: str,
    target_value: object,
    objective_id: int | None = None,
    unit: str = "count",
    direction: str = "higher",
    baseline_value: object = None,
    frequency: str = "quarterly",
    owner_staff_id: int | None = None,
) -> Record:
    actor, name = helpers.actor_text(actor, name, "name", 200)
    direction = validation.require_choice(direction, "direction", KPI_DIRECTIONS)
    frequency = validation.require_choice(frequency, "frequency", KPI_FREQUENCIES)
    target = _number(target_value, "target_value")
    baseline = _number(baseline_value, "baseline_value") if baseline_value is not None else None
    with store.write() as conn:
        helpers.check_ref(conn, "strategic_objectives", objective_id)
        helpers.check_ref(conn, "staff", owner_staff_id)
        kpi_id = helpers.insert_fields(
            conn,
            "kpis",
            objective_id=objective_id,
            name=name,
            unit=validation.require_text(unit, "unit", max_len=40),
            direction=direction,
            baseline_value=baseline,
            target_value=target,
            frequency=frequency,
            owner_staff_id=owner_staff_id,
        )
        return audit_row(conn, actor, "strategy.kpi_add", "kpis", kpi_id, name)


def record_measurement(
    store: Store,
    actor: str,
    *,
    kpi_id: int,
    period_start: object,
    period_end: object,
    value: object,
    note: str = "",
) -> Record:
    actor, start = helpers.actor_date(actor, period_start, "period_start")
    end = validation.parse_date(period_end, "period_end")
    validation.require_not_future(end, "period_end")
    if end < start:
        raise ValidationError("period_end must not be before period_start")
    measured = _number(value, "value")
    with store.write() as conn:
        kpi = helpers.get_row(conn, "kpis", kpi_id)
        if not kpi["active"]:
            raise StateError(f"KPI {kpi_id} is retired")
        overlap = conn.execute(
            "SELECT id FROM kpi_measurements WHERE kpi_id = ?"
            " AND period_start <= ? AND period_end >= ?",
            (kpi_id, end.isoformat(), start.isoformat()),
        ).fetchone()
        if overlap:
            raise RuleError(
                f"measurement overlaps existing period (id {overlap['id']}) for KPI {kpi_id}"
            )
        cur = conn.execute(
            "INSERT INTO kpi_measurements (kpi_id, period_start, period_end, value,"
            " note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                kpi_id,
                start.isoformat(),
                end.isoformat(),
                measured,
                validation.optional_text(note, "note"),
                helpers.now_iso(),
            ),
        )
        measurement_id = helpers.last_id(cur)
        helpers.audit(
            conn, actor, "strategy.kpi_measure", "kpi_measurements", measurement_id, str(measured)
        )
        return helpers.row_dict(helpers.get_row(conn, "kpi_measurements", measurement_id))


def retire_kpi(store: Store, actor: str, kpi_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        kpi = helpers.get_row(conn, "kpis", kpi_id)
        if not kpi["active"]:
            raise StateError(f"KPI {kpi_id} is already retired")
        helpers.update_fields(conn, "kpis", kpi_id, active=0)
        return audit_row(conn, actor, "strategy.kpi_retire", "kpis", kpi_id)


def _kpi_view(store: Store, kpi: Record) -> Record:
    latest = store.conn.execute(
        "SELECT * FROM kpi_measurements WHERE kpi_id = ? ORDER BY period_end DESC LIMIT 1",
        (kpi["id"],),
    ).fetchone()
    view = dict(kpi)
    if latest is None:
        view.update(latest_value=None, latest_period_end=None, attainment_pct=None, rag="no_data")
        return view
    value = float(latest["value"])
    target = float(kpi["target_value"])
    if target == 0:
        attainment = 100.0 if value == 0 else 0.0
    elif kpi["direction"] == "higher":
        attainment = round(100.0 * value / target, 1)
    else:
        attainment = round(100.0 * target / value, 1) if value else 100.0
    view.update(
        latest_value=value,
        latest_period_end=latest["period_end"],
        attainment_pct=attainment,
        rag="green" if attainment >= 100 else "amber" if attainment >= 80 else "red",
    )
    return view


def list_kpis(store: Store, *, objective_id: int | None = None) -> list[Record]:
    if objective_id is not None:
        rows = store.conn.execute(
            "SELECT * FROM kpis WHERE objective_id = ? ORDER BY id", (objective_id,)
        ).fetchall()
    else:
        rows = store.conn.execute("SELECT * FROM kpis ORDER BY id").fetchall()
    return [_kpi_view(store, helpers.row_dict(r)) for r in rows]


def strategy_report(store: Store, *, plan_id: int | None = None) -> Record:
    if plan_id is None:
        row = store.conn.execute(
            "SELECT * FROM strategic_plans WHERE status = 'active' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return {"plan": None, "objectives": [], "kpis": [], "rag_counts": {}}
        plan = helpers.row_dict(row)
    else:
        plan = helpers.row_dict(helpers.get_row(store.conn, "strategic_plans", plan_id))
    objectives = helpers.select_rows(
        store.conn, "strategic_objectives WHERE plan_id = ? ORDER BY theme, id", (plan["id"],)
    )
    live = [o for o in objectives if o["status"] != "dropped"]
    plan["objective_count"] = len(objectives)
    plan["mean_progress_pct"] = (
        round(sum(int(o["progress_pct"]) for o in live) / len(live), 1) if live else 0.0
    )
    kpis = [
        _kpi_view(store, helpers.row_dict(r))
        for r in store.conn.execute(
            "SELECT k.* FROM kpis k LEFT JOIN strategic_objectives o"
            " ON o.id = k.objective_id WHERE k.active = 1"
            " AND (o.plan_id = ? OR k.objective_id IS NULL) ORDER BY k.id",
            (plan["id"],),
        ).fetchall()
    ]
    rag: Counts = {}
    for kpi in kpis:
        rag[str(kpi["rag"])] = rag.get(str(kpi["rag"]), 0) + 1
    return {"plan": plan, "objectives": objectives, "kpis": kpis, "rag_counts": rag}
