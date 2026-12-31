"""Equipment detail/add/record bodies derived from one spec per domain.

See equipment_engine for the binding contract; this module owns the
three write/read bodies, equipment_engine the rest. Rounds 29-40 use
the plain/bespoke shapes; rounds 26-28 declare their earlier facts
(statuses, judged no-outcome events, retire, insert/validation
orders) in the spec and their judgements as hooks, so the same bodies
serve every equipment round.
"""

from datetime import date, timedelta
from typing import Any

from . import entries, helpers, history, national, validation
from .equipment_common import EquipmentSpec
from .equipment_hooks import Flags, LifecycleHooks, Values, run_pass_checks, sound_holds
from .errors import RuleError, StateError, ValidationError
from .store import Store

OUTCOMES = ("pass", "advisory", "fail")


def _label(spec: EquipmentSpec) -> str:
    return spec.lifecycle_label or spec.label


def _check_kwargs(name: str, kwargs: entries.Record, allowed: tuple[str, ...]) -> None:
    for key in kwargs:
        if key not in allowed:
            raise TypeError(f"{name}() got an unexpected keyword argument '{key}'")


def _required(name: str, kwargs: entries.Record, keys: tuple[str, ...]) -> None:
    missing = [key for key in keys if key not in kwargs]
    if missing:
        noun = "argument" if len(missing) == 1 else "arguments"
        quoted = [f"'{key}'" for key in missing]
        listed = (
            quoted[0]
            if len(quoted) == 1
            else ", ".join(quoted[:-1]) + f" and {quoted[-1]}"
            if len(quoted) == 2
            else ", ".join(quoted[:-1]) + f", and {quoted[-1]}"
        )
        raise TypeError(f"{name}() missing {len(missing)} required keyword-only {noun}: {listed}")


def _within(spec: EquipmentSpec, row: entries.Row, values: Values) -> bool:
    """True when every metric satisfies its judgement against the row."""
    for (metric, _default), (_key, limit, is_minimum) in zip(
        spec.metrics, spec.judgements, strict=True
    ):
        if is_minimum and values[metric] < int(row[limit]):
            return False
        if not is_minimum and values[metric] > int(row[limit]):
            return False
    return True


def detail(
    spec: EquipmentSpec,
    conn: entries.Conn,
    item_id: int,
    *,
    as_of: date | None = None,
    hooks: LifecycleHooks | None = None,
) -> entries.Record:
    day = as_of or date.today()
    item = helpers.row_dict(helpers.get_row(conn, spec.table, item_id))
    history.restore(conn, spec.table, item, day)
    if hooks is not None and hooks.derived_early is not None:
        hooks.derived_early(item)
    if hooks is not None and hooks.derived_early_day is not None:
        hooks.derived_early_day(item, day)
    metric_names = [name for name, _default in spec.metrics]
    latest_columns = [
        *([spec.outcome_field] if spec.has_outcome else []),
        *metric_names,
        *spec.flag_columns,
        spec.on_field,
    ]
    latest_row = conn.execute(
        f"SELECT {', '.join(latest_columns)} FROM {spec.test_table} "
        f"WHERE {spec.id_arg} = ? AND {spec.on_field} <= ? "
        f"ORDER BY {spec.on_field} DESC, id DESC LIMIT 1",
        (item_id, day.isoformat()),
    ).fetchone()
    latest = helpers.row_dict(latest_row) if latest_row else None
    if hooks is not None and hooks.derived_pre_due is not None:
        hooks.derived_pre_due(item, latest, day)
    if spec.due_style != "none":
        last = item[spec.last_field]
        interval = (
            spec.due_fixed_days if spec.due_style == "fixed" else int(item[spec.interval_field])
        )
        due = date.fromisoformat(str(last)) + timedelta(days=interval) if last else None
        item[f"next_{spec.due_noun or spec.noun}_due_on"] = entries.iso_or_none(due)
        item[f"{spec.due_noun or spec.noun}_overdue"] = bool(
            item["status"] != spec.terminal_status and (due is None or due < day)
        )
    if hooks is not None and hooks.derived_mid is not None:
        hooks.derived_mid(item)
    if hooks is not None and hooks.derived_latest is not None:
        hooks.derived_latest(item, latest)
    elif hooks is not None and hooks.latest_fields:
        entries.latest_fields(item, latest, hooks.latest_fields)
    elif hooks is None or hooks.derived_pre_due is None:
        item["latest_outcome"] = latest[spec.outcome_field] if latest else None
        for name in metric_names:
            item[f"latest_{name}"] = int(latest[name]) if latest else None
    if hooks is not None and hooks.derived is not None:
        hooks.derived(item, latest)
    if hooks is not None and hooks.derived_flags:
        entries.latest_flags(
            item,
            latest,
            item["status"] != spec.terminal_status,
            hooks.derived_flags,
            *hooks.derived_limits,
        )
    elif hooks is None:
        active = item["status"] != spec.terminal_status
        for index, (key, limit, is_minimum) in enumerate(spec.judgements):
            metric = spec.metrics[index][0]
            breached = bool(
                latest
                and (
                    int(latest[metric]) < int(item[limit])
                    if is_minimum
                    else int(latest[metric]) > int(item[limit])
                )
            )
            item[key] = bool(latest and active and breached)
        for index, key in enumerate(spec.flag_keys):
            column = spec.flag_columns[index]
            item[key] = bool(latest and active and (not int(latest[column])))
    item[f"{spec.noun}s"] = int(
        conn.execute(
            f"SELECT COUNT(*) FROM {spec.test_table} WHERE {spec.id_arg} = ? "
            f"AND {spec.on_field} <= ?",
            (item_id, day.isoformat()),
        ).fetchone()[0]
    )
    if hooks is not None and hooks.derived_late is not None:
        hooks.derived_late(item, conn)
    return item


def add(
    spec: EquipmentSpec,
    store: Store,
    actor: str,
    hooks: LifecycleHooks | None = None,
    **kwargs: Any,
) -> entries.Record:
    name = spec.functions[0]
    _check_kwargs(
        name,
        kwargs,
        (
            "code",
            "premises_id",
            "location_detail",
            *(field for field, _default in spec.text_fields),
            *(field for field, _default in spec.fields),
            *(spec.date_fields if "dates" in spec.insert_order else ()),
            *((spec.interval_field,) if "interval" in spec.insert_order else ()),
            *((spec.last_field,) if "last" in spec.insert_order else ()),
            "note",
        ),
    )
    _required(name, kwargs, ("code",))
    if spec.table == "water_heaters" and kwargs.get("min_stored_temp_c") is None:
        kwargs["min_stored_temp_c"] = national.storage_minimum()
    actor = helpers.require_actor(actor)
    code = validation.require_text(kwargs["code"], "code", max_len=60).upper()
    choices = dict(spec.text_choices)
    texts: dict[str, str] = {}
    values: Values = {}
    dates: dict[str, date | None] = {}
    interval = spec.interval
    last: date | None = None
    for group in spec.insert_order:
        if group == "text":
            for field, text_default in spec.text_fields:
                value: Any = kwargs.get(field, text_default)
                if field in choices:
                    value = validation.require_choice(value, field, choices[field])
                texts[field] = value
        elif group == "fields":
            for (field, default), (minimum, maximum) in zip(
                spec.fields, spec.field_ranges, strict=True
            ):
                raw = kwargs.get(
                    field,
                    None
                    if field in spec.add_raw_fields or field in spec.required_fields
                    else default,
                )
                if field in spec.required_fields and raw is None:
                    raise ValidationError(
                        f"{field} is required: state the clinic's own choice, none is assumed"
                    )
                elif field in spec.add_raw_fields and raw is None:
                    hook_default = (
                        hooks.field_default(field, texts)
                        if hooks is not None and hooks.field_default is not None
                        else None
                    )
                    values[field] = (
                        validation.require_int(raw, field, minimum=minimum, maximum=maximum)
                        if hook_default is None
                        else hook_default
                    )
                else:
                    values[field] = validation.require_int(
                        raw, field, minimum=minimum, maximum=maximum
                    )
        elif group == "dates":
            for field in spec.date_fields:
                raw_date = kwargs.get(field)
                dates[field] = (
                    validation.parse_date(raw_date, field) if raw_date is not None else None
                )
        elif group == "interval":
            interval = validation.require_int(
                kwargs.get(spec.interval_field, spec.interval),
                spec.interval_field,
                minimum=spec.interval_range[0],
                maximum=spec.interval_range[1],
            )
        elif group == "last":
            last_value = kwargs.get(spec.last_field)
            last = (
                validation.require_not_future(
                    validation.parse_date(last_value, spec.last_field), spec.last_field
                )
                if last_value is not None
                else None
            )
    location_detail = validation.optional_text(
        kwargs.get("location_detail", ""), "location_detail", max_len=300
    )
    note = validation.optional_text(kwargs.get("note", ""), "note")
    premises_id = kwargs.get("premises_id")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute(f"SELECT id FROM {spec.table} WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"{_label(spec)} {code} already exists")
        columns = ["code", "premises_id", "location_detail"]
        params: list[Any] = [code, premises_id, location_detail]
        for group in spec.insert_order:
            if group == "text":
                for field, _text_default in spec.text_fields:
                    columns.append(field)
                    params.append(texts[field])
            elif group == "fields":
                for field, _field_default in spec.fields:
                    columns.append(field)
                    params.append(values[field])
            elif group == "dates":
                for field in spec.date_fields:
                    columns.append(field)
                    field_date = dates[field]
                    params.append(entries.iso_or_none(field_date))
            elif group == "status":
                columns.append("status")
                params.append(spec.add_status)
            elif group == "interval":
                columns.append(spec.interval_field)
                params.append(interval)
            elif group == "last":
                columns.append(spec.last_field)
                params.append(entries.iso_or_none(last))
        columns += ["note", "created_at", "updated_at"]
        params += [note, helpers.now_iso(), helpers.now_iso()]
        placeholders = ", ".join("?" for _ in columns)
        cur = conn.execute(
            f"INSERT INTO {spec.table} ({', '.join(columns)}) VALUES ({placeholders})", params
        )
        new_id = helpers.last_id(cur)
        helpers.audit(conn, actor, f"{spec.audit_base}.add", spec.table, new_id, code)
        return detail(spec, conn, new_id, hooks=hooks)


def record(
    spec: EquipmentSpec,
    store: Store,
    actor: str,
    item_id: int,
    hooks: LifecycleHooks | None = None,
    **kwargs: Any,
) -> entries.Record:
    _check_kwargs(
        spec.record_fn,
        kwargs,
        (
            spec.by_field,
            *((spec.outcome_field,) if spec.has_outcome else ()),
            spec.on_field,
            *(metric for metric, _default in spec.metrics),
            *spec.flag_columns,
            spec.detail_field,
            "note",
        ),
    )
    _required(
        spec.record_fn,
        kwargs,
        (
            spec.by_field,
            *((spec.outcome_field,) if spec.has_outcome else ()),
            *spec.required_metrics,
        ),
    )
    actor = helpers.require_actor(actor)
    flags: Flags = {column: kwargs.get(column, invert) for _cli, column, invert in spec.flag_table}
    outcome = ""
    day = date.today()
    values: Values = {}
    detail_text = ""
    note = ""
    for group in spec.record_validation_order:
        if group == "outcome":
            if spec.has_outcome:
                outcome = validation.require_choice(
                    kwargs[spec.outcome_field], spec.outcome_field, spec.outcome_choices
                )
        elif group == "on":
            on_value = kwargs.get(spec.on_field)
            day = (
                validation.parse_date(on_value, spec.on_field)
                if on_value is not None
                else date.today()
            )
            if day > validation.today():
                raise ValidationError(
                    f"{spec.on_field} is in the future; record the test when it happens"
                )
        elif group == "metrics":
            pairs = list(zip(spec.metrics, spec.metric_ranges, strict=True))
            split = len(pairs)
            if hooks is not None and hooks.metric_checks_after is not None:
                split = hooks.metric_checks_after
            for index, ((metric, default), (minimum, maximum)) in enumerate(pairs):
                if index == split and hooks is not None and hooks.metric_checks is not None:
                    hooks.metric_checks(values)
                values[metric] = validation.require_int(
                    kwargs.get(metric, default), metric, minimum=minimum, maximum=maximum
                )
            if split >= len(pairs) and hooks is not None and hooks.metric_checks is not None:
                hooks.metric_checks(values)
        elif group == "detail":
            detail_text = validation.optional_text(
                kwargs.get(spec.detail_field, ""), spec.detail_field, max_len=500
            )
            if not spec.has_outcome and hooks is not None and hooks.verdict is not None:
                outcome = hooks.verdict(
                    values, flags, helpers.get_row(store.conn, spec.table, item_id)
                )
            if hooks is not None and hooks.detail_required is not None:
                if hooks.detail_required(values, flags, outcome) and not detail_text:
                    raise ValidationError(hooks.detail_required_message)
            elif outcome == "fail" and not detail_text:
                raise ValidationError(f"a failed {spec.noun} requires a defects record")
        elif group == "pre":
            if hooks is not None and hooks.pre_rules and outcome == "pass":
                run_pass_checks(hooks.pre_rules, None, values, flags)
            if hooks is not None and hooks.pre_record is not None:
                hooks.pre_record(values, flags, outcome)
        elif group == "note":
            note = validation.optional_text(kwargs.get("note", ""), "note")
    with store.write() as conn:
        helpers.active_staff(conn, kwargs[spec.by_field])
        row = helpers.get_row(conn, spec.table, item_id)
        if row["status"] == spec.terminal_status:
            suffix = (
                f"; cannot {spec.cannot_verb or spec.verb}" if spec.decommissioned_cannot else ""
            )
            raise StateError(f"{_label(spec)} {item_id} is {spec.terminal_status}{suffix}")
        if hooks is not None and hooks.record_rules and outcome == "pass":
            run_pass_checks(hooks.record_rules, row, values, flags)
        if hooks is not None and hooks.record_checks is not None:
            hooks.record_checks(row, values, flags, outcome)
        if hooks is not None and hooks.record_checks_detail is not None:
            hooks.record_checks_detail(row, values, flags, outcome, detail_text)
        elif hooks is None and outcome == "pass":
            if not _within(spec, row, values):
                raise ValidationError("a pass requires measured values within the stated limits")
            if not all(flags.values()):
                raise ValidationError(f"a pass requires {spec.sound_parts} sound")
        if (
            spec.record_date_order
            and row[spec.last_field]
            and day.isoformat() < str(row[spec.last_field])
        ):
            raise ValidationError(
                f"{spec.on_field} cannot be before the last {spec.last_noun or spec.noun}"
            )
        columns = [spec.id_arg, spec.by_field, spec.on_field]
        params: list[Any] = [item_id, kwargs[spec.by_field], day.isoformat()]
        for group in spec.event_order:
            if group == "outcome":
                columns.append(spec.outcome_field)
                params.append(outcome)
            elif group == "metrics":
                for metric, _default in spec.metrics:
                    columns.append(metric)
                    params.append(values[metric])
            elif group == "flags":
                for column in spec.flag_columns:
                    columns.append(column)
                    params.append(int(flags[column]))
        columns += [spec.detail_field, "note", "created_at", "updated_at"]
        params += [detail_text, note, helpers.now_iso(), helpers.now_iso()]
        placeholders = ", ".join("?" for _ in columns)
        cur = conn.execute(
            f"INSERT INTO {spec.test_table} ({', '.join(columns)}) VALUES ({placeholders})", params
        )
        event_id = helpers.last_id(cur)
        history.remember(conn, spec.table, row, day)
        if hooks is not None and hooks.post_insert is not None:
            if spec.record_updates_last:
                conn.execute(
                    f"UPDATE {spec.table} SET {spec.last_field} = ?, updated_at = ? WHERE id = ?",
                    (day.isoformat(), helpers.now_iso(), item_id),
                )
            status = hooks.post_insert(conn, item_id, row, values, flags, outcome)
            if status is not None:
                conn.execute(
                    f"UPDATE {spec.table} SET status = ?, updated_at = ? WHERE id = ?",
                    (status, helpers.now_iso(), item_id),
                )
        else:
            if hooks is not None and hooks.status_for is not None:
                status = hooks.status_for(row, values, flags, outcome)
            else:
                if hooks is not None and hooks.sound_rules:
                    sound = (outcome != "fail" if spec.has_outcome else True) and sound_holds(
                        hooks.sound_rules, row, values, flags
                    )
                elif hooks is not None and hooks.sound is not None:
                    sound = hooks.sound(row, values, flags, outcome)
                elif hooks is None:
                    sound = (
                        outcome != "fail"
                        and _within(spec, row, values)
                        and all(flags[column] for column in spec.flag_columns[:-1])
                    )
                else:
                    sound = outcome != "fail"
                status = spec.sound_status if sound else spec.unsound_status
            if spec.record_updates_last:
                conn.execute(
                    f"UPDATE {spec.table} SET status = ?, {spec.last_field} = ?, "
                    "updated_at = ? WHERE id = ?",
                    (status, day.isoformat(), helpers.now_iso(), item_id),
                )
            else:
                conn.execute(
                    f"UPDATE {spec.table} SET status = ?, updated_at = ? WHERE id = ?",
                    (status, helpers.now_iso(), item_id),
                )
        audit_detail = (
            hooks.audit_value(row, values, flags, outcome)
            if hooks is not None and hooks.audit_value is not None
            else outcome
        )
        helpers.audit(
            conn, actor, f"{spec.record_audit_base}.record", spec.test_table, event_id, audit_detail
        )
        result = detail(spec, conn, item_id, hooks=hooks)
        if hooks is not None and hooks.record_extra is not None:
            hooks.record_extra(result, values, flags, outcome)
        return result
