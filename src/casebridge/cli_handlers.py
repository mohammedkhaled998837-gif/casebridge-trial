"""Command dispatch: map parsed arguments to service-layer calls."""

import argparse
from collections.abc import Callable

from . import csv_import, helpers, reports, screen, settings, transfer
from .cli_handlers_equipment import bespoke_equipment_handlers
from .command_registry import DECLARED_COMMANDS
from .command_spec import command_handlers
from .equipment_common import handlers as equipment_handlers
from .equipment_registry import EQUIPMENT_GROUPS
from .errors import SetupRequiredError, ValidationError
from .store import Store

_COUNTRY_COMMAND_PREFIXES = (
    "rota-",
    "report-rota",
    "water-",
    "report-water",
    "air-monitor",
    "air-reading",
    "report-air",
    "fuel-tank",
    "report-fuel-tanks",
    "report-attention",
    "health",
    "status",
    "metrics",
)


def _validate_actor(store: Store, actor: str, command: str) -> str:
    """CLI actor must be a real active staff member (name or staff:<id>),
    or a role an active staff member holds; forged names refused.
    Bootstrap: with no staff yet, staff-add may create the first."""
    if not actor:
        return actor
    rows = store.conn.execute("SELECT id, name, role FROM staff WHERE active = 1").fetchall()
    if not rows:
        return actor
    if actor.startswith("staff:"):
        staff_id = actor.split(":", 1)[1]
        for row in rows:
            if str(row[0]) == staff_id:
                return f"{row[1]} (staff {row[0]})"
        raise ValidationError(f"actor {actor!r} is not an active staff member")
    for row in rows:
        if actor == row[1]:
            return f"{row[1]} (staff {row[0]})"
    if actor in {row[2] for row in rows}:
        return actor  # role actor, e.g. coordinator on duty
    raise ValidationError(
        f"actor {actor!r} is not an active staff member; use a staff name or staff:<id>"
    )


def dispatch(store: Store, args: argparse.Namespace) -> object:
    actor = _validate_actor(store, args.actor, args.command)
    if args.command.startswith(_COUNTRY_COMMAND_PREFIXES):
        # Premises limits belong to a named country; never apply one
        # country's limits silently in another.
        country = getattr(args, "country", "") or ""
        if args.command in ("health", "status", "metrics") and not country.strip():
            # First command on a fresh install: setup has not been
            # done. Say so and name the first step; never assume a
            # default country.
            known = ", ".join(sorted(c.country for c in settings.COUNTRIES.values()))
            raise SetupRequiredError(
                "not set up yet: no country chosen, and no default country "
                "is assumed. Start with: casebridge --db clinic.db "
                '--country "<your country>" health, or set CASEBRIDGE_COUNTRY '
                f"(sourced settings exist for: {known})"
            )
        settings.country_settings(country)
    handlers: dict[str, Callable[[], object]] = {
        "report-summary": lambda: reports.summary(
            store, today=args.today, clinic_timezone=args.clinic_timezone
        ),
        "report-caseload": lambda: reports.caseload(store),
        "report-deadlines": lambda: reports.deadline_report(
            store,
            today=args.today,
            within_days=args.within_days,
            clinic_timezone=args.clinic_timezone,
        ),
        "report-funder": lambda: reports.funder_report(
            store,
            since=args.since,
            until=args.until,
            small_cell_threshold=args.small_cell_threshold,
            clinic_timezone=args.clinic_timezone,
        ),
        "report-funder-csv": lambda: reports.write_funder_csv(
            store,
            args.path,
            since=args.since,
            until=args.until,
            small_cell_threshold=args.small_cell_threshold,
            clinic_timezone=args.clinic_timezone,
        ),
        "report-funnel": lambda: reports.intake_funnel(store, since=args.since, until=args.until),
        "report-interpreters": lambda: reports.interpreter_usage(store),
        "report-interpreter-hours": lambda: reports.interpreter_hours(store),
        "report-outcomes": lambda: reports.outcome_report(store),
        "report-referrals": lambda: reports.referral_aging(
            store, today=args.today, clinic_timezone=args.clinic_timezone
        ),
        "csv-import": lambda: csv_import.import_csv_file(
            store,
            actor,
            args.entity,
            args.path,
            args.encoding,
            currency=getattr(args, "currency", "") or "",
            clinic_timezone=getattr(args, "clinic_timezone", "") or "",
        ),
        "csv-export": lambda: csv_import.write_csv_export(
            store,
            args.entity,
            args.path,
            masked=args.masked,
            currency=getattr(args, "currency", "") or "",
        ),
        "export": lambda: transfer.write_export(store, args.path),
        "import": lambda: transfer.import_bundle(
            store, actor, transfer.read_import_file(args.path)
        ),
        "screen": lambda: screen.screen_command(str(store.path), args.choices_file, args.port),
        "audit-list": lambda: (
            helpers.verify_audit_chain(store)
            if args.verify_chain
            else helpers.list_audit(
                store,
                entity=args.entity,
                limit=args.limit,
                actor=args.audit_actor,
                action=args.action,
                since=args.since,
                until=args.until,
                timezone_name=args.timezone,
            )
        ),
    }
    for commands in DECLARED_COMMANDS:
        handlers.update(command_handlers(store, actor, args, commands))
    handlers.update(bespoke_equipment_handlers(store, actor, args))
    for _round, specs, modules in EQUIPMENT_GROUPS[1:]:
        handlers.update(equipment_handlers(specs, modules, store, actor, args))
    handler = handlers.get(args.command)
    if handler is None:  # argparse restricts choices; this guards future drift.
        raise ValidationError(f"unknown command: {args.command}")
    return handler()
