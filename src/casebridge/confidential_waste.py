"""Confidential waste: secure bins and witnessed collections.

Operations only. Paper that cannot go in ordinary recycling waits in
locked confidential-waste bins until a contractor collects it for
secure destruction. Each bin records where it stands and how full
it is; a bin at or over the clinic's own full percent is full and
needs a collection booked. That percent is the clinic's choice with
no external source, so it is stated by the clinic and never invented
here; without one, fullness is not assessed.
A collection is scheduled, then recorded collected only with a
named staff witness and the contractor's certificate reference, or
recorded missed so it is rebooked rather than forgotten. Collecting
empties the bin. Bin locations and certificate references never
export as a CSV register, never appear in report entries, and never
enter audit details. This tracks the container and the handover;
it never records what was in the bin.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

BIN_STATUSES = validation.ACTIVE_RETIRED
COLLECTION_STATUSES = ("scheduled", "collected", "missed", "cancelled")


def _checked_full_percent(full_percent: int | None) -> int | None:
    if full_percent is None:
        return None
    return validation.require_int(full_percent, "full_percent", minimum=1, maximum=100)


def _bin_flags(
    conn: Conn, waste_bin: Record, day: date, bin_id: int, full_percent: int | None = None
) -> None:
    if waste_bin["status"] != "active":
        waste_bin["full"] = False
    elif full_percent is None:
        waste_bin["full"] = None
    else:
        waste_bin["full"] = helpers.row_int(waste_bin, "fill_percent") >= full_percent
    scheduled = helpers.first_row(
        conn,
        "SELECT * FROM waste_collections WHERE bin_id = ? AND status = 'scheduled'"
        " ORDER BY scheduled_on, id LIMIT 1",
        (bin_id,),
    )
    waste_bin["scheduled_collection"] = (
        {
            "collection_id": helpers.row_int(scheduled, "id"),
            "scheduled_on": helpers.row_text(scheduled, "scheduled_on"),
            "overdue": helpers.row_text(scheduled, "scheduled_on") < day.isoformat(),
        }
        if scheduled is not None
        else None
    )
    waste_bin["needs_collection"] = (
        False if scheduled is not None or waste_bin["full"] is False else waste_bin["full"]
    )
    missed = helpers.row_count(
        conn, "waste_collections WHERE bin_id = ? AND status = 'missed'", (bin_id,)
    )
    waste_bin["missed_collections"] = int(missed)


def bin_detail(
    conn: Conn, bin_id: int, *, as_of: date | None = None, full_percent: int | None = None
) -> Record:
    """One bin with fill posture against the clinic's full percent.

    Without ``full_percent`` an active bin's fullness is not assessed
    (``full`` is None) instead of judged against an invented number.
    """
    full_percent = _checked_full_percent(full_percent)
    waste_bin, day = helpers.detail_row(conn, "waste_bins", bin_id, as_of)
    _bin_flags(conn, waste_bin, day, bin_id, full_percent)
    return waste_bin


def add_bin(
    store: Store,
    actor: str,
    *,
    code: str,
    location_detail: str,
    premises_id: int | None = None,
    capacity_litres: int = 0,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    location_detail, capacity_litres = helpers.text_int(
        location_detail,
        "location_detail",
        capacity_litres,
        "capacity_litres",
        0,
        100_000,
        max_len=200,
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if helpers.first_row(conn, "SELECT id FROM waste_bins WHERE code = ?", (code,)):
            raise RuleError(f"confidential-waste bin {code} already exists")
        bin_id = helpers.insert_audited(
            conn,
            actor,
            "waste_bins",
            "waste.bin_add",
            "code premises_id location_detail capacity_litres note",
            (code, premises_id, location_detail, capacity_litres, note),
        )
        return bin_detail(conn, bin_id)


def record_fill(
    store: Store, actor: str, bin_id: int, *, fill_percent: int, on: object = None
) -> Record:
    actor, fill_percent = helpers.actor_int(actor, fill_percent, "fill_percent", 0, 100)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    with store.write() as conn:
        waste_bin = helpers.get_row(conn, "waste_bins", bin_id)
        if waste_bin["status"] != "active":
            raise StateError(f"confidential-waste bin {bin_id} is {waste_bin['status']}")
        helpers.update_audited(
            conn,
            actor,
            "waste_bins",
            bin_id,
            "waste.fill",
            "fill_percent",
            (fill_percent,),
            audit_detail=f"fill={fill_percent}",
        )
        return bin_detail(conn, bin_id, as_of=day)


def retire_bin(store: Store, actor: str, bin_id: int, *, note: str = "") -> Record:
    actor = helpers.require_actor(actor)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        waste_bin = bin_detail(conn, bin_id)
        if waste_bin["status"] != "active":
            raise StateError(f"confidential-waste bin {bin_id} is {waste_bin['status']}")
        if helpers.row_int(waste_bin, "fill_percent") > 0:
            raise RuleError(
                f"bin {waste_bin['code']} is {waste_bin['fill_percent']}% full;"
                " empty it before retiring"
            )
        if waste_bin["scheduled_collection"] is not None:
            raise RuleError(f"bin {waste_bin['code']} still has a scheduled collection")
        helpers.update_fields(
            conn,
            "waste_bins",
            bin_id,
            "status note",
            ("retired", helpers.or_stored(note, waste_bin, "note")),
        )
        return audited(conn, actor, "waste.bin_retire", "waste_bins", bin_id, bin_detail)


def _collection_flags(conn: Conn, collection: Record, day: date, collection_id: int) -> None:
    waste_bin = helpers.get_row(conn, "waste_bins", helpers.row_int(collection, "bin_id"))
    collection["bin_code"] = helpers.row_text(waste_bin, "code")
    collection["overdue"] = bool(
        collection["status"] == "scheduled"
        and helpers.row_text(collection, "scheduled_on") < day.isoformat()
    )


collection_detail = listing.detail_maker(
    "waste_collections", _collection_flags, id_name="collection_id"
)


def schedule_collection(
    store: Store,
    actor: str,
    *,
    bin_id: int,
    scheduled_on: object,
    supplier_id: int | None = None,
    note: str = "",
) -> Record:
    actor, scheduled = helpers.actor_date(actor, scheduled_on, "scheduled_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        waste_bin = bin_detail(conn, bin_id, as_of=scheduled)
        if waste_bin["status"] != "active":
            raise StateError(f"confidential-waste bin {bin_id} is {waste_bin['status']}")
        if waste_bin["scheduled_collection"] is not None:
            raise RuleError(f"bin {waste_bin['code']} already has a scheduled collection")
        helpers.check_ref(conn, "suppliers", supplier_id)
        collection_id = helpers.insert_audited(
            conn,
            actor,
            "waste_collections",
            "waste.collection_schedule",
            "bin_id supplier_id scheduled_on note",
            (bin_id, supplier_id, scheduled, note),
        )
        return collection_detail(conn, collection_id, as_of=scheduled)


def record_collection(
    store: Store,
    actor: str,
    collection_id: int,
    *,
    outcome: str,
    witnessed_by_staff_id: int | None = None,
    certificate_ref: str = "",
    weight_grams: int = 0,
    on: object = None,
    note: str = "",
) -> Record:
    """Record a scheduled collection collected, missed or cancelled."""
    actor, outcome, day, certificate_ref = helpers.transition_inputs(
        actor,
        outcome,
        ("collected", "missed", "cancelled"),
        on,
        certificate_ref,
        "outcome/on/certificate_ref:120",
    )
    weight_grams = validation.require_int(
        weight_grams, "weight_grams", minimum=0, maximum=10_000_000
    )
    note = validation.optional_text(note, "note")
    if outcome == "collected":
        if witnessed_by_staff_id is None:
            raise ValidationError("a confidential-waste collection requires a staff witness")
        if not certificate_ref:
            raise ValidationError(
                "a confidential-waste collection requires a certificate reference"
            )
    if outcome in ("missed", "cancelled") and not note:
        raise ValidationError(f"recording a collection {outcome} requires a note")
    with store.write() as conn:
        collection = helpers.get_row(conn, "waste_collections", collection_id)
        if collection["status"] != "scheduled":
            raise StateError(f"waste collection {collection_id} is {collection['status']}")
        if witnessed_by_staff_id is not None:
            helpers.active_staff(conn, witnessed_by_staff_id)
        helpers.update_fields(
            conn,
            "waste_collections",
            collection_id,
            "status collected_on certificate_ref weight_grams witnessed_by_staff_id note",
            (
                outcome,
                day if outcome == "collected" else None,
                certificate_ref if outcome == "collected" else "",
                weight_grams if outcome == "collected" else 0,
                witnessed_by_staff_id,
                helpers.or_stored(note, collection, "note"),
            ),
        )
        if outcome == "collected":
            helpers.update_fields(
                conn,
                "waste_bins",
                helpers.row_int(collection, "bin_id"),
                "fill_percent last_emptied_on",
                (0, day),
            )
        helpers.audit(
            conn, actor, "waste.collection_record", "waste_collections", collection_id, outcome
        )
        return collection_detail(conn, collection_id, as_of=day)


def list_bins(
    store: Store,
    *,
    status: str | None = None,
    as_of: object = None,
    full_percent: int | None = None,
) -> list[Record]:
    """Bins with fill posture against the clinic's full percent.

    ``full_percent`` is the clinic's own choice; omitted, an active
    bin's fullness is not assessed instead of judged against an
    invented number.
    """
    full_percent = _checked_full_percent(full_percent)
    return listing.detail_list(
        store,
        "waste_bins|code",
        bin_detail,
        (("choice", "status", status, BIN_STATUSES), ("day", as_of)),
        detail_kwargs={"full_percent": full_percent},
    )


list_collections = listing.detail_lister(
    "waste_collections|scheduled_on, id|status:str? bin_id:int? as_of:object",
    collection_detail,
    ("choice:status;day;parent:bin_id:waste_bins", COLLECTION_STATUSES),
)


def waste_report(store: Store, *, as_of: object = None, full_percent: int | None) -> Record:
    """Waste report; full bins judged only by the clinic's percent.

    ``full_percent`` must be passed explicitly: a number is the
    clinic's own choice, and None means fullness is not assessed
    (totals are None). The program invents no percent of its own.
    """
    full_percent = _checked_full_percent(full_percent)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    bins = list_bins(store, as_of=day, full_percent=full_percent)
    collections = list_collections(store, as_of=day)
    # Report entries omit bin locations and certificate references.
    entries = helpers.project_all(
        bins,
        "bin_id=id code premises_id status fill_percent full needs_collection "
        "scheduled_collection last_emptied_on missed_collections",
    )
    collected = helpers.matching(collections, "status", "collected")
    overdue = helpers.flagged(collections, "overdue")
    return {
        "as_of": day.isoformat(),
        "full_percent": full_percent,
        "bins": entries,
        "full_bins": helpers.flagged(entries, "full"),
        "bins_needing_collection": helpers.flagged(entries, "needs_collection"),
        "overdue_collections": [
            {"collection_id": c["id"], "bin_code": c["bin_code"], "scheduled_on": c["scheduled_on"]}
            for c in overdue
        ],
        "totals": {
            "bins": len(entries),
            "active_bins": helpers.status_count(entries, "active"),
            "full_bins": (None if full_percent is None else helpers.count(entries, "full")),
            "bins_needing_collection": (
                None if full_percent is None else helpers.count(entries, "needs_collection")
            ),
            "scheduled_collections": helpers.status_count(collections, "scheduled"),
            "overdue_collections": len(overdue),
            "collected": len(collected),
            "missed": helpers.status_count(collections, "missed"),
            "total_weight_grams": helpers.field_sum(collected, "weight_grams"),
        },
    }
