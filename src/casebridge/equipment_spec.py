"""The declared facts one equipment domain derives its units from.

Split from equipment_common at the file-size seam: this module holds
the spec dataclass only (data, no builders), so round registries can
declare facts without importing the builder machinery. The
declaration-block parser lives in equipment_spec_parse.
"""

import argparse
from collections.abc import Callable
from dataclasses import dataclass, field

from .attention_common import Bucket

Add = Callable[[str, str], argparse.ArgumentParser]
Handlers = dict[str, Callable[[], object]]
# (field name, handler default when the CLI argument is omitted)
Field = tuple[str, int]
# (CLI flag dest, event column, invert: column = not flag)
FlagSpec = tuple[str, str, bool]


@dataclass(frozen=True)
class EquipmentSpec:
    """One equipment domain: every name/default the round units derive."""

    singular: str  # kebab, e.g. "overhead-crane"
    # kebab, e.g. "overhead-cranes"; empty derives singular + "s"
    plural: str = field(default="", kw_only=True)
    # e.g. "crane_id"; empty derives snake(singular) + "_id"
    id_arg: str = field(default="", kw_only=True)
    fields: tuple[Field, ...] = ()  # integer register fields, declared order
    interval: int = 182  # handler default for the interval-days argument
    metrics: tuple[Field, ...] = ()  # integer event measurements
    flags: tuple[str, ...] = ()  # part names; CLI --<part>-failed, column <part>_ok
    # Attention bucket key and message suffix; empty derives from the
    # last flag part ("<part>_faulty", "<part> failed its latest test").
    faulty: tuple[str, str] = ("", "")
    functions: tuple[str, str, str, str] = ("", "", "", "")  # add, decommission, list, report
    count_tests: bool = False  # health counts include the event-table rows
    add_or: bool = False  # add defaults use `value or default`, not None-check
    # Schema defaults that differ from the handler defaults above, by field
    # name (including the interval field); empty when they agree.
    schema_overrides: tuple[Field, ...] = ()
    # Bespoke-round facts (29-32); defaults are the plain test shape.
    verb: str = "test"  # event command verb, e.g. "inspect"
    noun: str = "test"  # event noun, e.g. "inspection"
    interval_field: str = ""  # empty derives from verb/noun
    last_field: str = ""  # empty derives from verb/noun
    by_field: str = ""  # empty derives from verb/noun
    on_field: str = ""  # empty derives from verb/noun
    record_fn: str = ""  # empty derives from verb/noun
    list_events_fn: str = ""  # empty derives from verb/noun
    table_override: str = ""
    event_table_override: str = ""
    label_override: str = ""
    labels_override: str = ""
    helps: tuple[str, ...] = ()  # six hand-written help texts, command order
    text_fields: tuple[tuple[str, str], ...] = ()  # (name, default), before int fields
    flag_specs: tuple[FlagSpec, ...] = ()  # overrides the derived part flags
    add_none_fields: tuple[str, ...] = ()  # add fields using None-check despite add_or
    list_filters: tuple[str, ...] = ()  # extra text list filters, after --status
    report_due_default: int = 30
    buckets: tuple[Bucket, ...] = ()  # attention buckets; empty derives the plain three
    attention_no_skip: tuple[str, ...] = ()
    count_prefix: str = ""  # overdue-count key prefix; empty derives from id_arg
    count_overdue: bool = True
    count_extra: tuple[tuple[str, str], ...] = ()
    # Lifecycle facts consumed by equipment_engine (all equipment
    # rounds; bespoke rounds declare their judgements as domain hooks).
    field_ranges: tuple[tuple[int, int], ...] = ()  # (min, max) per field
    metric_ranges: tuple[tuple[int, int], ...] = ()  # (min, max) per metric
    interval_range: tuple[int, int] = (1, 1825)  # (min, max) interval days
    # Allowed values per text field, validated on add and list filter.
    text_choices: tuple[tuple[str, tuple[str, ...]], ...] = ()
    audit_override: str = ""  # audit action base; empty derives from id_arg
    record_audit_override: str = ""  # record audit base; empty derives
    decommissioned_cannot: bool = True  # "...; cannot <verb>" in StateError
    # Per metric: (derived detail key, register limit field, True when
    # the metric must reach the limit, False when it must stay under).
    judgements: tuple[tuple[str, str, bool], ...] = ()
    available_key: str = ""  # report aggregate key over in-use entries
    # Exact part list in the pass-requires message; empty derives the
    # flag parts joined (judged rounds only, where the message is used).
    sound_parts: str = ""
    flag_keys_override: tuple[str, ...] = ()  # derived detail keys per flag
    # Earlier-round facts (26-28); defaults are the 29-40 shape.
    commands: tuple[str, ...] = ()  # six explicit command names
    # Register column groups in DDL/CSV/transfer order; tokens are
    # text, fields, dates, status, interval and last.
    register_order: tuple[str, ...] = ("text", "fields", "status", "interval", "last")
    # Add-command argument groups in parser order; tokens are text,
    # premises, location, fields, dates, interval and last.
    add_order: tuple[str, ...] = ("premises", "location", "text", "fields", "interval", "last")
    date_fields: tuple[str, ...] = ()  # nullable date columns, passed raw on add
    add_raw_fields: tuple[str, ...] = ()  # int fields passed raw (None allowed)
    status_default: str = "in_use"
    # Event column groups in DDL/CSV/transfer order; tokens are
    # outcome, metrics and flags. Judged rounds omit the outcome.
    event_order: tuple[str, ...] = ("outcome", "metrics", "flags")
    # Event argument groups in parser order; tokens are by, outcome,
    # on, metrics and flags.
    event_arg_order: tuple[str, ...] = ("by", "outcome", "on", "metrics", "flags")
    outcome_field: str = "outcome"  # verdict column/argument name
    required_metrics: tuple[str, ...] = ()  # measurements the CLI requires
    # Register fields the clinic must state on add: no handler, CLI or
    # schema default is invented for them (the declared field default
    # is only the spec shape and is never applied).
    required_fields: tuple[str, ...] = ()
    detail_field: str = "defects_detail"  # private event detail column
    report_due_arg: str = "due_within_days"  # empty: report takes no due window
    list_as_of: bool = True
    attention_area: str = ""  # empty derives the register table name
    attention_isolated: str = "out_of_service"
    attention_skip_flags: tuple[tuple[str, str], ...] = ()
    attention_skip_statuses: tuple[tuple[str, tuple[str, ...]], ...] = ()
    attention_skip_unless_flags: tuple[tuple[str, str], ...] = ()
    count_status: str = "out_of_service"
    count_overdue_key: str = ""
    count_overdue_sql: str = ""
    # Lifecycle facts for the earlier rounds (26-28); defaults are the
    # 29-40 shape. Statuses are the list-filter choices in order; the
    # terminal status ends the lifecycle (decommissioned or retired),
    # sound/unsound are the statuses a recorded event leaves behind.
    statuses: tuple[str, ...] = ("in_use", "out_of_service", "decommissioned")
    terminal_status: str = "decommissioned"
    sound_status: str = "in_use"
    unsound_status: str = "out_of_service"
    detail_name_override: str = ""  # empty derives from id_arg
    outcome_choices: tuple[str, ...] = ("pass", "advisory", "fail")
    # Add-insert column groups after code/premises/location; tokens are
    # text, fields, dates, status, interval and last.
    insert_order: tuple[str, ...] = ("text", "fields", "interval", "last")
    add_status: str = ""  # status written on add; empty omits the column
    lifecycle_label: str = ""  # label in lifecycle errors; empty uses label
    record_updates_last: bool = True  # event refreshes the last-event date
    record_date_order: bool = True  # event date may not precede the last
    cannot_verb: str = ""  # verb in the terminal record error; empty uses verb
    last_noun: str = ""  # noun in the date-order error; empty uses noun
    # Due derivation: "interval" from the register interval field,
    # "fixed" a stated day count, "none" no due/overdue keys.
    due_style: str = "interval"
    due_fixed_days: int = 0
    due_noun: str = ""  # noun in due/overdue keys; empty uses noun
    report_entries_key: str = ""  # empty uses the register table name
    report_overdue: bool = True  # report carries the overdue bucket
    report_overdue_key: str = ""  # empty derives <noun>_overdue
    detail_as_of: bool = True  # detail accepts an as_of date
    never_key: str = ""  # empty derives never_<verb>ed from the verb
    never_by_count: bool = False  # never bucket by event count, not last date
    report_due_max: int = 365  # ceiling for the report due-window argument
    advisory_after_buckets: bool = False  # advisory bucket follows hook buckets
    # Record validation group order; tokens are outcome, on, metrics,
    # detail, pre and note.
    record_validation_order: tuple[str, ...] = ("outcome", "on", "metrics", "detail", "pre", "note")

    def __post_init__(self) -> None:
        """Derive the names a spec need not restate.

        ``plural`` defaults to singular + "s", ``id_arg`` to
        snake(singular) + "_id", and ``functions`` to the plain
        add/decommission/list/report names over singular/plural, and
        the event field/function names derive from verb/noun.
        Specs whose names break those shapes declare them explicitly.
        """
        snake = self.singular.replace("-", "_")
        past = self.verb + ("d" if self.verb.endswith("e") else "ed")
        derived = {
            "interval_field": f"{self.noun}_interval_days",
            "last_field": f"last_{self.noun}_on",
            "by_field": f"{past}_by_staff_id",
            "on_field": f"{past}_on",
            "record_fn": f"record_{self.noun}",
            "list_events_fn": f"list_{self.noun}s",
        }
        for name, value in derived.items():
            if not getattr(self, name):
                object.__setattr__(self, name, value)
        if not any(self.faulty) and self.flags:
            part = self.flags[-1]
            object.__setattr__(
                self,
                "faulty",
                (f"{part}_faulty", f"{part.replace('_', ' ')} failed its latest test"),
            )
        if not self.sound_parts and self.judgements and self.flags:
            object.__setattr__(
                self, "sound_parts", ", ".join(part.replace("_", " ") for part in self.flags)
            )
        if not self.plural:
            object.__setattr__(self, "plural", f"{self.singular}s")
        if not self.id_arg:
            object.__setattr__(self, "id_arg", f"{snake}_id")
        if not any(self.functions):
            plural_snake = self.plural.replace("-", "_")
            object.__setattr__(
                self,
                "functions",
                (
                    f"add_{snake}",
                    f"decommission_{snake}",
                    f"list_{plural_snake}",
                    f"{snake}_report",
                ),
            )

    @property
    def detail_name(self) -> str:
        return self.detail_name_override or f"{self.id_arg.removesuffix('_id')}_detail"

    @property
    def has_outcome(self) -> bool:
        """True when the event table carries an outcome/verdict column."""
        return "outcome" in self.event_order

    @property
    def command_names(self) -> tuple[str, ...]:
        """The six CLI commands: add, event, decommission, list,
        event list and report, in registration order."""
        if self.commands:
            return self.commands
        return (
            f"{self.singular}-add",
            f"{self.singular}-{self.verb}",
            f"{self.singular}-decommission",
            f"{self.singular}-list",
            f"{self.singular}-{self.noun}-list",
            f"report-{self.plural}",
        )

    @property
    def label(self) -> str:
        return self.label_override or self.singular.replace("-", " ")

    @property
    def labels(self) -> str:
        return self.labels_override or self.plural.replace("-", " ")

    @property
    def table(self) -> str:
        return self.table_override or self.plural.replace("-", "_")

    @property
    def test_table(self) -> str:
        return self.event_table_override or f"{self.id_arg.removesuffix('_id')}_tests"

    @property
    def flag_table(self) -> tuple[FlagSpec, ...]:
        if self.flag_specs:
            return self.flag_specs
        return tuple((f"{part}_failed", f"{part}_ok", True) for part in self.flags)

    def schema_default(self, name: str, handler_default: int) -> int:
        return dict(self.schema_overrides).get(name, handler_default)

    @property
    def audit_base(self) -> str:
        return self.audit_override or self.id_arg.removesuffix("_id")

    @property
    def record_audit_base(self) -> str:
        return self.record_audit_override or f"{self.audit_base}_{self.noun}"

    @property
    def flag_columns(self) -> tuple[str, ...]:
        return tuple(column for _cli, column, _invert in self.flag_table)

    @property
    def flag_keys(self) -> tuple[str, ...]:
        """Derived detail keys per part: isolating parts fail, the
        reported part is faulty."""
        if self.flag_keys_override:
            return self.flag_keys_override
        return tuple(
            f"{part}_faulty" if index == len(self.flags) - 1 else f"{part}_failed"
            for index, part in enumerate(self.flags)
        )

    @property
    def aggregate_fields(self) -> tuple[str, ...]:
        """Register fields whose product is summed over in-use entries
        for the report aggregate: the capacity field(s) before the two
        limit fields, or the first field when it is itself the limit."""
        names = tuple(name for name, _default in self.fields)
        return names[:-2] or names[:1]
