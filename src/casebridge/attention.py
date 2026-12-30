"""One coordinator attention list across the clinic subsystems.

Each subsystem already reports its own posture; this aggregates
the items that need a human decision soon — lapsed volunteer
training, overdue supervision, grant reporting deadlines and
overspend risk, retention items due or held, surveys closing with
few responses — into a single severity-ordered list. Read-only:
acting on an item stays with the subsystem commands.
"""

from datetime import date

from . import air_quality
from .attention_common import item_adder
from .attention_core import add_core_attention
from .attention_operations import add_operations_attention
from .attention_registry import ATTENTION_BUILDERS
from .entries import Record
from .settings import CountrySettings, UserChoiceSettings
from .store import Store
from .validation import parse_date

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _attention_report_body(
    store: Store, day: date, choices: UserChoiceSettings, country: CountrySettings | None = None
) -> Record:
    items: list[Record] = []
    add = item_adder(items)
    add_core_attention(store, day, choices, add)
    add_operations_attention(store, day, choices, add)
    # Core matter deadlines inside the clinic attention window.
    from datetime import timedelta as _td

    horizon = (day + _td(days=choices.attention_within_days)).isoformat()
    for row in store.conn.execute(
        "SELECT d.id, d.title, d.due_on, d.matter_id FROM deadlines d"
        " JOIN matters m ON m.id = d.matter_id"
        " WHERE d.status = 'pending' AND m.status != 'closed'"
        " AND d.due_on <= ? ORDER BY d.due_on, d.id",
        (horizon,),
    ).fetchall():
        overdue = str(row[2]) < day.isoformat()
        (add.high if overdue else add.medium)(
            "deadlines",
            f"deadline '{row[1]}' for matter {row[3]} "
            f"{'was due' if overdue else 'is due'} {row[2]}",
            int(row[0]),
        )
    for row in store.conn.execute(
        "SELECT id, queue, offer_expires_on FROM waitlist_entries"
        " WHERE status = 'offered' AND offer_expires_on <= ?"
        " ORDER BY offer_expires_on, id",
        (horizon,),
    ).fetchall():
        add.medium("waitlist", f"waitlist offer {row[0]} ({row[1]}) expires {row[2]}", int(row[0]))
    for row in store.conn.execute(
        "SELECT id, organisation, follow_up_on FROM referrals"
        " WHERE status IN ('sent','accepted') AND follow_up_on IS NOT NULL"
        " AND follow_up_on <= ? ORDER BY follow_up_on, id",
        (horizon,),
    ).fetchall():
        add.medium(
            "referrals", f"referral {row[0]} to {row[1]} follow-up due {row[2]}", int(row[0])
        )
    for builder in ATTENTION_BUILDERS:
        items.extend(builder(store, day))
    if country is not None:
        # Named country limit applies, not the operator band: replace
        # band-based air items with this country's CO2 action level.
        items[:] = [
            i for i in items if not (i["area"] == "air_quality" and "latest band" in i["message"])
        ]
        for entry in air_quality.air_report(store, as_of=day)["monitors"]:
            ppm = entry["latest_co2_ppm"]
            if (
                entry["status"] == "in_use"
                and ppm is not None
                and int(ppm) > country.co2_action_ppm
            ):
                add.medium(
                    "air_quality",
                    f"air monitor {entry['code']} CO2 {ppm}ppm above {country.country}"
                    f" action limit {country.co2_action_ppm}ppm",
                    int(entry["monitor_id"]),
                )
    items.sort(key=lambda i: (SEVERITY_ORDER[i["severity"]], i["area"], i["message"]))
    counts = {
        severity: sum(1 for i in items if i["severity"] == severity) for severity in SEVERITY_ORDER
    }
    report: Record = {"as_of": day.isoformat(), "counts": counts, "items": items}
    if country is not None:
        report["country"] = country.country
        report["co2_action_ppm"] = country.co2_action_ppm
    return report


def attention_report(
    store: Store,
    *,
    as_of: object = None,
    choices: UserChoiceSettings,
    country: CountrySettings | None = None,
) -> Record:
    day = parse_date(as_of, "as_of") if as_of is not None else date.today()
    return _attention_report_body(store, day, choices, country)
