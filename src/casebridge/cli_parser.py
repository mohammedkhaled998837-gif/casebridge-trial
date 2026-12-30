"""Argument parser construction. No domain rules here."""

import argparse

from . import __version__
from .cli_parser_equipment import add_bespoke_equipment_commands
from .command_registry import DECLARED_COMMANDS
from .command_spec import add_commands
from .csv_exports import CLI_EXPORT_ENTITIES
from .csv_import import CSV_SCHEMAS
from .equipment_common import add_commands as add_equipment_commands
from .equipment_registry import EQUIPMENT_GROUPS


def build_parser(currency: str = "") -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="casebridge",
        description="Legal-aid clinic administration: intakes, conflict checks,"
        " matters, deadlines, appointments, interpreters, referrals."
        " Operations only; not legal advice.",
    )
    parser.add_argument("--version", action="version", version=f"casebridge {__version__}")
    parser.add_argument("--db", default="casebridge.db", help="SQLite database path")
    parser.add_argument(
        "--actor",
        default="",
        help="who is performing the action (required for changes; recorded in the audit log)",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON instead of text")
    parser.add_argument(
        "--country",
        default="",
        help="named country setting for premises limits (rota rest, water, air, "
        "fuel bund); required for those commands, e.g. 'United Kingdom'",
    )
    parser.add_argument(
        "--currency",
        default=currency,
        help="clinic currency ISO 4217 code (e.g. EGP, JPY, KWD); money amounts "
        "and csv-import/csv-export use its minor unit",
    )
    parser.add_argument(
        "--log-level",
        default=None,
        help="structured JSON log level for stderr (DEBUG/INFO/WARNING/ERROR);"
        " defaults to $CASEBRIDGE_LOG_LEVEL or WARNING",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_text)

    for commands in DECLARED_COMMANDS:
        add_commands(add, commands, currency)
    add_bespoke_equipment_commands(add)
    for _round, specs, _modules in EQUIPMENT_GROUPS[1:]:
        add_equipment_commands(add, specs)

    p = add("report-summary", "operational summary counts")
    p.add_argument("--today")
    p.add_argument(
        "--clinic-timezone",
        default="",
        help="clinic IANA timezone (e.g. Africa/Cairo); today and report "
        "day bounds use clinic midnight, not the device clock",
    )

    add("report-caseload", "open matters per staff member")
    p = add("report-deadlines", "overdue and upcoming deadlines")
    p.add_argument("--today")
    p.add_argument(
        "--within-days", type=int, required=True, help="your clinic attention window in days"
    )
    p.add_argument(
        "--clinic-timezone",
        default="",
        help="clinic IANA timezone (e.g. Africa/Cairo); today and report "
        "day bounds use clinic midnight, not the device clock",
    )

    p = add("report-funder", "anonymised aggregate outcomes for funders")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument(
        "--small-cell-threshold",
        type=int,
        required=True,
        help="your clinic small-cell privacy choice",
    )
    p.add_argument(
        "--clinic-timezone",
        default="",
        help="clinic IANA timezone (e.g. Africa/Cairo); today and report "
        "day bounds use clinic midnight, not the device clock",
    )
    p = add("report-funder-csv", "write the funder report as CSV (0600)")
    p.add_argument("path")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument(
        "--small-cell-threshold",
        type=int,
        required=True,
        help="your clinic small-cell privacy choice",
    )
    p.add_argument(
        "--clinic-timezone",
        default="",
        help="clinic IANA timezone (e.g. Africa/Cairo); today and report "
        "day bounds use clinic midnight, not the device clock",
    )
    p = add("report-funnel", "intake funnel")
    p.add_argument("--since")
    p.add_argument("--until")
    add("report-interpreters", "interpreter usage")
    add("report-interpreter-hours", "booked interpreter hours (appointments + sessions)")
    add("report-outcomes", "closed-matter outcomes by code and issue")
    p = add("report-referrals", "open referrals with aging")
    p.add_argument("--today")
    p.add_argument(
        "--clinic-timezone",
        default="",
        help="clinic IANA timezone (e.g. Africa/Cairo); today and report "
        "day bounds use clinic midnight, not the device clock",
    )

    p = add("csv-import", "import a register from CSV with per-row savepoints")
    p.add_argument("entity", choices=tuple(CSV_SCHEMAS))
    p.add_argument("path")
    p.add_argument("--encoding", help="file encoding if not UTF-8, e.g. windows-1256")
    p.add_argument(
        "--clinic-timezone",
        default="",
        help="clinic IANA timezone (e.g. Africa/Cairo); today and report "
        "day bounds use clinic midnight, not the device clock",
    )

    p = add("csv-export", "export a register as CSV (0600)")
    p.add_argument("entity", choices=CLI_EXPORT_ENTITIES)
    p.add_argument("path")
    p.add_argument(
        "--masked", action="store_true", help="mask name/contact/income/summary columns for sharing"
    )

    p = add("export", "export the database as JSON")
    p.add_argument("path")
    p = add("import", "import a JSON export into an empty database")
    p.add_argument("path")
    p = add("screen", "local clinic screen on 127.0.0.1 (same code as commands)")
    p.add_argument("--choices-file", required=True)
    p.add_argument("--port", type=int, default=8765)
    p = add("audit-list", "recent audit entries")
    p.add_argument("--entity")
    p.add_argument("--actor-filter", dest="audit_actor")
    p.add_argument("--action")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--timezone", default="")
    p.add_argument("--verify-chain", action="store_true")
    p.add_argument("--limit", type=int, default=100)
    return parser
