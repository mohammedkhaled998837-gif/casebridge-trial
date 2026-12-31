"""Thin CLI: parse, call the service layer, format. No domain rules here."""

import json
import logging
import sqlite3
import sys
import time
from pathlib import Path

from . import clinic_currency, errortracking, observability
from .cli_handlers import dispatch
from .cli_parser import build_parser
from .errors import CasebridgeError, ValidationError
from .settings import currency_exponent
from .store import Store


def _render(value: object, as_json: bool) -> str:
    if as_json:
        return json.dumps(value, indent=2, ensure_ascii=False, default=str)
    if isinstance(value, list):
        if not value:
            return "(none)"
        lines = []
        for item in value:
            if isinstance(item, dict):
                # Dict fields carry real figures (e.g. funding totals
                # per currency, the only money shown when currencies
                # are mixed and the combined total is None), so show
                # each entry inline instead of dropping the field.
                lines.append(
                    "  ".join(
                        f"{k}="
                        + (
                            ",".join(
                                f"{name}:{amount}"
                                for name, amount in sorted(v.items(), key=lambda pair: str(pair[0]))
                            )
                            or "(none)"
                            if isinstance(v, dict)
                            else str(v)
                        )
                        for k, v in item.items()
                        if not isinstance(v, list)
                    )
                )
            else:
                lines.append(str(item))
        return "\n".join(lines)
    if isinstance(value, dict):
        lines = []
        # Health carries hundreds of zero gauges beside the core
        # status; text mode keeps the core and non-zero gauges only.
        # --json still prints every gauge.
        health_like = {"status", "version", "schema_version", "counts", "problems"} <= set(value)
        core = {
            "status",
            "version",
            "schema_version",
            "expected_schema_version",
            "integrity",
            "foreign_key_violations",
            "database",
            "database_bytes",
            "database_mode",
            "database_permissions",
            "log_level",
            "error_tracking",
            "counts",
            "problems",
        }
        for key, item in value.items():
            if (
                health_like
                and key not in core
                and isinstance(item, int)
                and not isinstance(item, bool)
                and item == 0
            ):
                continue
            if isinstance(item, list) and item and isinstance(item[0], dict):
                lines.append(f"{key}:")
                lines.extend("  " + line for line in _render(item, False).splitlines())
            elif isinstance(item, dict):
                # Count maps (health/export) carry hundreds of zero
                # entries; a person reading the terminal needs the
                # non-zero ones. --json still prints every count.
                shown = item
                # Per-currency money maps are not count maps: a
                # currency with 0 spent still has to be shown.
                if (
                    item
                    and not key.endswith("_by_currency")
                    and all(isinstance(v, int) and not isinstance(v, bool) for v in item.values())
                ):
                    shown = {k: v for k, v in item.items() if v}
                inner = "  ".join(f"{k}={v}" for k, v in shown.items())
                lines.append(f"{key}: {inner}" if inner else f"{key}: (none)")
            else:
                lines.append(f"{key}={item}")
        return "\n".join(lines)
    return str(value)


# Grant commands whose money belongs to an existing grant: the
# amount is read in that grant's saved currency, never the clinic
# currency, and a differing --currency is refused.
_GRANT_MONEY_COMMANDS = frozenset(
    {
        "grant-budget",
        "grant-virement",
        "grant-expense",
        "grant-expense-correct",
        "grant-payment-schedule",
    }
)
_GLOBAL_VALUE_OPTIONS = frozenset({"--db", "--actor", "--currency", "--country", "--log-level"})


def _option_value(tokens: list[str], name: str) -> str:
    for index, word in enumerate(tokens):
        if word == name and index + 1 < len(tokens):
            return tokens[index + 1].strip()
        if word.startswith(name + "="):
            return word.split("=", 1)[1].strip()
    return ""


def _first_positional(tokens: list[str]) -> str:
    """Grant money commands have one value per option, except --separate."""
    iterator = iter(tokens)
    for token in iterator:
        if not token.startswith("-"):
            return token
        if "=" not in token and not (len(token) > 3 and "--separate".startswith(token)):
            next(iterator, None)
    return ""


def _prescan(argv: list[str] | None) -> dict[str, str]:
    """Money conversion happens while parsing, so the currency the
    amount is read in must be known before the parser is built:
    a grant command reads in the grant's saved currency, grant-add
    in the currency it saves, and every other command in the
    database's one saved clinic currency (or the --currency that
    declares it)."""
    tokens = list(argv) if argv is not None else sys.argv[1:]
    found = {"db": "casebridge.db", "currency": "", "command": "", "grant_currency": ""}
    index = 0
    while index < len(tokens):
        word = tokens[index]
        if word in _GLOBAL_VALUE_OPTIONS and index + 1 < len(tokens):
            if word == "--db":
                found["db"] = tokens[index + 1]
            elif word == "--currency":
                found["currency"] = tokens[index + 1].strip().upper()
            index += 2
        elif word.startswith("--db="):
            found["db"] = word.split("=", 1)[1]
            index += 1
        elif word.startswith("--currency="):
            found["currency"] = word.split("=", 1)[1].strip().upper()
            index += 1
        elif word.startswith("-"):
            index += 1
        else:
            found["command"] = word
            rest = tokens[index + 1 :]
            break
    else:
        rest = []
    command = found["command"]
    if command == "grant-add":
        found["grant_currency"] = _option_value(rest, "--currency").upper()
    elif command in _GRANT_MONEY_COMMANDS:
        grant_id = _first_positional(rest)
        found["grant_currency"] = _saved_grant_currency(
            found["db"], grant_id, expense=command == "grant-expense-correct"
        )
    elif command and not command.startswith("grant-"):
        found["grant_currency"] = _saved_clinic_currency(found["db"])
    return found


def _saved_grant_currency(db: str, grant_id: str, *, expense: bool = False) -> str:
    if not grant_id.isdigit() or not Path(db).exists():
        return ""
    try:
        store = Store(db)
        try:
            row = store.conn.execute(
                "SELECT currency FROM grants WHERE id = "
                "(SELECT grant_id FROM grant_expenses WHERE id = ?)"
                if expense
                else "SELECT currency FROM grants WHERE id = ?",
                (int(grant_id),),
            ).fetchone()
            return str(row[0]).upper() if row else ""
        finally:
            store.close()
    except (sqlite3.Error, OSError, CasebridgeError):
        # Named database/file errors only; the real dispatch reports
        # them. Anything else is a bug and must surface.
        return ""


def _saved_clinic_currency(db: str) -> str:
    if not Path(db).exists():
        return ""
    try:
        store = Store(db)
        try:
            return clinic_currency.saved_currency(store.conn)
        finally:
            store.close()
    except (sqlite3.Error, OSError, CasebridgeError):
        # Named database/file errors only; the real dispatch reports
        # them. Anything else is a bug and must surface.
        return ""


def main(argv: list[str] | None = None) -> int:
    scan = _prescan(argv)
    command = scan["command"]
    declared = scan["currency"]
    saved = scan["grant_currency"]
    # Grant money reads in the grant's currency; other money in the
    # declared currency, else the database's saved clinic currency.
    currency = saved or declared if command.startswith("grant-") else declared or saved
    parser = build_parser(currency)
    for code in {declared, saved} - {""}:
        try:
            currency_exponent(code)
        except ValueError:
            parser.error(
                "--currency must be an ISO 4217 currency code like EGP, JPY or KWD "
                "(https://www.iso.org/iso-4217-currency-codes.html), "
                f"not {code!r}; check for a typo"
            )
    args = parser.parse_args(argv)
    logger = observability.configure_logging(args.log_level)
    errortracking.init_error_tracking()
    started = time.monotonic()
    try:
        store = Store(args.db)
        try:
            if command in _GRANT_MONEY_COMMANDS or command == "grant-add":
                if declared and saved and declared != saved:
                    raise ValidationError(
                        f"this grant's currency is {saved}; --currency {declared} "
                        "differs, so the amount would be read in the wrong "
                        "currency and the command is refused"
                    )
                if command == "grant-add" and not getattr(args, "currency", ""):
                    args.currency = declared
            elif command.startswith("grant-"):
                pass  # grant money never touches the clinic currency
            elif declared:
                # One saved clinic currency per database; changing it
                # while amounts exist is refused inside set_currency.
                args.currency = clinic_currency.set_currency(store.conn, declared)
            elif saved:
                args.currency = saved
            result = dispatch(store, args)
        finally:
            store.close()
    except CasebridgeError as exc:
        observability.log_event(
            logger,
            logging.WARNING,
            "command.failed",
            command=args.command,
            error_code=exc.code,
            exit_code=exc.exit_code,
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
        if args.json:
            print(json.dumps(exc.as_dict(), ensure_ascii=False), file=sys.stderr)
        else:
            print(f"error [{exc.code}]: {exc.message}", file=sys.stderr)
        return exc.exit_code
    except Exception as exc:  # unexpected: report, never leak internals
        errortracking.capture_unexpected(exc, command=args.command)
        observability.log_event(
            logger,
            logging.ERROR,
            "command.crashed",
            command=args.command,
            error_class=type(exc).__name__,
            exit_code=2,
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
        if args.json:
            print(
                json.dumps(
                    {"error": "internal_error", "message": "unexpected internal error"},
                    ensure_ascii=False,
                ),
                file=sys.stderr,
            )
        else:
            print("error [internal_error]: unexpected internal error", file=sys.stderr)
        return 2
    observability.log_event(
        logger,
        logging.INFO,
        "command.succeeded",
        command=args.command,
        exit_code=0,
        duration_ms=round((time.monotonic() - started) * 1000, 1),
    )
    print(_render(result, args.json))
    # Partial CSV import: good rows committed, failures reported.
    if isinstance(result, dict) and result.get("partial"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
