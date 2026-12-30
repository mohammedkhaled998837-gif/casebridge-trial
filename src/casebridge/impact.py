"""Impact measurement framework (theory of change, aggregate only).

Outcomes form a short -> medium -> long hierarchy; indicators
measure an outcome with a baseline, target and method; periodic
measurements never overlap; evidence records say how strong the
support for a contribution claim is. Nothing here records an
individual client's case or judges its merits.
"""

from typing import Any

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError, ValidationError
from .store import Store

LEVELS = ("short", "medium", "long")
LEVEL_ORDER = {name: index for index, name in enumerate(LEVELS)}
OUTCOME_STATUSES = ("active", "achieved", "retired")
DIRECTIONS = ("higher", "lower")
FREQUENCIES = ("monthly", "quarterly", "annual")
EVIDENCE_KINDS = ("survey", "administrative", "interview", "case_study", "external")
STRENGTHS = ("weak", "moderate", "strong")


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field} must be a number")
    return float(value)


def add_outcome(
    store: Store,
    actor: str,
    *,
    title: str,
    level: str = "short",
    parent_id: int | None = None,
    objective_id: int | None = None,
    description: str = "",
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    level = validation.require_choice(level, "level", LEVELS)
    with store.write() as conn:
        if parent_id is not None:
            parent = helpers.get_row(conn, "impact_outcomes", parent_id)
            if LEVEL_ORDER[str(parent["level"])] <= LEVEL_ORDER[level]:
                raise RuleError("a parent outcome must sit at a longer horizon than its child")
        helpers.check_ref(conn, "strategic_objectives", objective_id)
        return helpers.insert_row(
            conn,
            actor,
            "impact_outcomes",
            "impact.outcome_add",
            "title level parent_id objective_id description",
            (
                title,
                level,
                parent_id,
                objective_id,
                validation.optional_text(description, "description"),
            ),
            audit_detail=level,
        )


def transition_outcome(store: Store, actor: str, outcome_id: int, status: str) -> entries.Record:
    actor, status = helpers.actor_choice(actor, status, "status", OUTCOME_STATUSES)
    with store.write() as conn:
        outcome = helpers.get_row(conn, "impact_outcomes", outcome_id)
        if outcome["status"] == status:
            raise StateError(f"outcome {outcome_id} is already {status}")
        if status == "achieved":
            measured = conn.execute(
                "SELECT COUNT(*) FROM impact_measurements m"
                " JOIN impact_indicators i ON i.id = m.indicator_id"
                " WHERE i.outcome_id = ?",
                (outcome_id,),
            ).fetchone()[0]
            if not measured:
                raise RuleError("an outcome needs at least one measurement before 'achieved'")
        return helpers.update_row(
            conn,
            actor,
            "impact_outcomes",
            outcome_id,
            "impact.outcome_transition",
            "status",
            (status,),
            audit_detail=status,
        )


def list_outcomes(store: Store, *, level: entries.OptText = None) -> list[entries.Record]:
    if level is not None:
        validation.require_choice(level, "level", LEVELS)
        rows = store.conn.execute(
            "SELECT * FROM impact_outcomes WHERE level = ? ORDER BY id", (level,)
        ).fetchall()
    else:
        rows = store.conn.execute(
            "SELECT * FROM impact_outcomes ORDER BY CASE level"
            " WHEN 'short' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, id"
        ).fetchall()
    return helpers.rows_dict(rows)


def add_indicator(
    store: Store,
    actor: str,
    *,
    outcome_id: int,
    name: str,
    target_value: object,
    unit: str = "percent",
    direction: str = "higher",
    baseline_value: object = None,
    method: str = "",
    frequency: str = "quarterly",
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name", 300)
    direction = validation.require_choice(direction, "direction", DIRECTIONS)
    frequency = validation.require_choice(frequency, "frequency", FREQUENCIES)
    target = _number(target_value, "target_value")
    baseline = _number(baseline_value, "baseline_value") if baseline_value is not None else None
    if baseline is not None and baseline == target:
        raise ValidationError("baseline_value must differ from target_value")
    with store.write() as conn:
        outcome = helpers.get_row(conn, "impact_outcomes", outcome_id)
        if outcome["status"] == "retired":
            raise StateError(f"outcome {outcome_id} is retired")
        return helpers.insert_row(
            conn,
            actor,
            "impact_indicators",
            "impact.indicator_add",
            "outcome_id name unit direction baseline_value target_value method frequency",
            (
                outcome_id,
                name,
                validation.require_text(unit, "unit", max_len=50),
                direction,
                baseline,
                target,
                validation.optional_text(method, "method"),
                frequency,
            ),
            audit_detail=name,
        )


def record_measurement(
    store: Store,
    actor: str,
    *,
    indicator_id: int,
    period_start: object,
    period_end: object,
    value: object,
    sample_size: int = 0,
    note: str = "",
) -> entries.Record:
    actor, start = helpers.actor_date(actor, period_start, "period_start")
    validation.require_not_future(start, "period_start")
    end = validation.parse_date(period_end, "period_end")
    validation.require_not_future(end, "period_end")
    if end < start:
        raise ValidationError("period_end must not be before period_start")
    measured = _number(value, "value")
    sample_size = validation.require_int(sample_size, "sample_size", minimum=0, maximum=10_000_000)
    with store.write() as conn:
        indicator = helpers.get_row(conn, "impact_indicators", indicator_id)
        if not indicator["active"]:
            raise StateError(f"indicator {indicator_id} is retired")
        overlap = conn.execute(
            "SELECT id FROM impact_measurements WHERE indicator_id = ?"
            " AND period_start <= ? AND period_end >= ?",
            (indicator_id, end.isoformat(), start.isoformat()),
        ).fetchone()
        if overlap:
            raise RuleError(
                f"measurement period overlaps measurement {overlap['id']} for this indicator"
            )
        measurement_id = helpers.insert_created(
            conn,
            "impact_measurements",
            indicator_id=indicator_id,
            period_start=start.isoformat(),
            period_end=end.isoformat(),
            value=measured,
            sample_size=sample_size,
            note=validation.optional_text(note, "note"),
        )
        return audit_row(
            conn, actor, "impact.measure", "impact_measurements", measurement_id, str(measured)
        )


def retire_indicator(store: Store, actor: str, indicator_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        indicator = helpers.get_row(conn, "impact_indicators", indicator_id)
        if not indicator["active"]:
            raise StateError(f"indicator {indicator_id} is already retired")
        helpers.update_fields(conn, "impact_indicators", indicator_id, active=0)
        return audit_row(conn, actor, "impact.indicator_retire", "impact_indicators", indicator_id)


def _attainment(indicator: entries.Record, latest: float | None) -> entries.Record:
    target = float(indicator["target_value"])
    baseline = indicator["baseline_value"]
    if latest is None:
        return {"latest_value": None, "progress_pct": None, "rag": "unmeasured"}
    if baseline is not None and float(baseline) != target:
        progress = (latest - float(baseline)) / (target - float(baseline)) * 100
    elif target:
        progress = (
            latest / target * 100
            if indicator["direction"] == "higher"
            else (
                100.0 if latest <= target else max(0.0, 100 - (latest - target) / abs(target) * 100)
            )
        )
    else:
        progress = 100.0 if latest == 0 else 0.0
    progress = round(max(0.0, min(150.0, progress)), 1)
    rag = "green" if progress >= 90 else "amber" if progress >= 60 else "red"
    return {"latest_value": latest, "progress_pct": progress, "rag": rag}


def list_indicators(store: Store, *, outcome_id: int | None = None) -> list[entries.Record]:
    sql = "SELECT * FROM impact_indicators"
    params: list[Any] = []
    if outcome_id is not None:
        sql += " WHERE outcome_id = ?"
        params.append(outcome_id)
    rows = store.conn.execute(sql + " ORDER BY outcome_id, id", params).fetchall()
    result = []
    for row in rows:
        indicator = helpers.row_dict(row)
        latest = store.conn.execute(
            "SELECT value, period_end, sample_size FROM impact_measurements"
            " WHERE indicator_id = ? ORDER BY period_end DESC, id DESC LIMIT 1",
            (indicator["id"],),
        ).fetchone()
        indicator.update(_attainment(indicator, float(latest["value"]) if latest else None))
        first = store.conn.execute(
            "SELECT value FROM impact_measurements WHERE indicator_id = ?"
            " ORDER BY period_end ASC, id ASC LIMIT 1",
            (indicator["id"],),
        ).fetchone()
        count = store.conn.execute(
            "SELECT COUNT(*) FROM impact_measurements WHERE indicator_id = ?", (indicator["id"],)
        ).fetchone()[0]
        indicator["measurement_count"] = int(count)
        indicator["change_since_first"] = (
            round(float(latest["value"]) - float(first["value"]), 3)
            if latest and first and count > 1
            else None
        )
        indicator["latest_period_end"] = latest["period_end"] if latest else None
        indicator["latest_sample_size"] = int(latest["sample_size"]) if latest else None
        result.append(indicator)
    return result


def add_evidence(
    store: Store,
    actor: str,
    *,
    outcome_id: int,
    title: str,
    kind: str = "survey",
    source: str = "",
    period_start: object = None,
    period_end: object = None,
    strength: str = "moderate",
    summary: str = "",
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    kind = validation.require_choice(kind, "kind", EVIDENCE_KINDS)
    strength = validation.require_choice(strength, "strength", STRENGTHS)
    start = (
        validation.parse_date(period_start, "period_start") if period_start is not None else None
    )
    end = validation.parse_date(period_end, "period_end") if period_end is not None else None
    if start is not None:
        validation.require_not_future(start, "period_start")
    if end is not None:
        validation.require_not_future(end, "period_end")
    if start and end and end < start:
        raise ValidationError("period_end must not be before period_start")
    with store.write() as conn:
        helpers.get_row(conn, "impact_outcomes", outcome_id)
        evidence_id = helpers.insert_created(
            conn,
            "impact_evidence",
            outcome_id=outcome_id,
            kind=kind,
            title=title,
            source=validation.optional_text(source, "source", max_len=300),
            period_start=entries.iso_or_none(start),
            period_end=entries.iso_or_none(end),
            strength=strength,
            summary=validation.optional_text(summary, "summary"),
        )
        return audit_row(
            conn, actor, "impact.evidence_add", "impact_evidence", evidence_id, strength
        )


def impact_report(store: Store) -> entries.Record:
    outcomes = list_outcomes(store)
    indicators = list_indicators(store)
    by_outcome: dict[int, list[entries.Record]] = {}
    for indicator in indicators:
        by_outcome.setdefault(int(indicator["outcome_id"]), []).append(indicator)
    rows = []
    for outcome in outcomes:
        own = by_outcome.get(int(outcome["id"]), [])
        strengths = helpers.group_counts(
            store.conn, "strength", "impact_evidence WHERE outcome_id = ?", (outcome["id"],)
        )
        measured = [i for i in own if i["progress_pct"] is not None]
        rows.append(
            {
                **outcome,
                "indicators": own,
                "indicator_count": len(own),
                "measured_count": len(measured),
                "mean_progress_pct": (
                    round(sum(float(i["progress_pct"]) for i in measured) / len(measured), 1)
                    if measured
                    else None
                ),
                "evidence_by_strength": strengths,
                "evidence_count": sum(strengths.values()),
                "claim_supported": bool(measured) and bool(strengths),
            }
        )
    return {
        "outcomes": rows,
        "totals": {
            "outcomes": len(rows),
            "indicators": len(indicators),
            "measured_indicators": sum(1 for i in indicators if i["progress_pct"] is not None),
            "unsupported_claims": sum(1 for r in rows if not r["claim_supported"]),
        },
    }


list_evidence = listing.row_lister(
    "impact_evidence|outcome_id, id|outcome_id:int?", "*", "eq:outcome_id"
)
