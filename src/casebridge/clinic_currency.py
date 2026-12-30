"""The database's one saved clinic currency.

Clinic money (incomes, expenses, thresholds) is stored as integer
minor units with no currency column of its own, so the database
itself remembers which ISO 4217 currency those minor units belong
to. The first declaration saves it; changing it once amounts exist
is refused, because the same stored number would silently mean a
different amount at another currency's exponent. Grant money is
excluded: each grant carries its own saved currency.
"""

import sqlite3

from .errors import ValidationError
from .settings import currency_exponent, normalise_currency

_TABLE = "clinic_currency"
# Grant tables hold money in the grant's own currency, not the
# clinic currency, so they never block a clinic currency change.
_GRANT_TABLES = frozenset({"grants", "grant_budgets", "grant_expenses", "grant_payments"})


def saved_currency(conn: sqlite3.Connection) -> str:
    """The clinic currency saved in this database, or '' if none yet."""
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (_TABLE,)
    ).fetchone()
    if not exists:
        return ""
    row = conn.execute(f"SELECT currency FROM {_TABLE} WHERE id = 1").fetchone()
    return str(row[0]) if row else ""


def amounts_exist(conn: sqlite3.Connection) -> bool:
    """Any non-zero clinic-currency amount stored in the database."""
    tables = [
        str(row[0])
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    ]
    for table in tables:
        if table in _GRANT_TABLES or table == _TABLE:
            continue
        columns = [
            str(row[1])
            for row in conn.execute(f"PRAGMA table_info({table})")
            if str(row[1]).endswith("_cents")
        ]
        for column in columns:
            found = conn.execute(
                f"SELECT 1 FROM {table} WHERE {column} IS NOT NULL AND {column} != 0 LIMIT 1"
            ).fetchone()
            if found:
                return True
    return False


def set_currency(conn: sqlite3.Connection, currency: str, *, previous: str = "") -> str:
    """Save ``currency`` as the database's clinic currency.

    ``previous`` is a currency declared outside the database (the
    choices file) for databases saved before this record existed.
    A different currency is refused while amounts exist; with no
    amounts yet the clinic may still correct its choice.
    """
    currency = normalise_currency(currency)
    if not currency:
        return saved_currency(conn)
    try:
        currency_exponent(currency)
    except ValueError:
        raise ValidationError(
            "currency must be an ISO 4217 currency code like EGP, JPY or KWD "
            f"(https://www.iso.org/iso-4217-currency-codes.html), not {currency!r}"
        ) from None
    existing = saved_currency(conn) or normalise_currency(previous)
    if existing and existing != currency and amounts_exist(conn):
        raise ValidationError(
            f"clinic currency is {existing} and amounts are already recorded in it; "
            f"changing it to {currency} would reinterpret every stored amount, "
            "so the change is refused"
        )
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {_TABLE} ("
        "id INTEGER PRIMARY KEY CHECK (id = 1), currency TEXT NOT NULL)"
    )
    conn.execute(
        f"INSERT INTO {_TABLE} (id, currency) VALUES (1, ?)"
        " ON CONFLICT (id) DO UPDATE SET currency = excluded.currency",
        (currency,),
    )
    return currency
