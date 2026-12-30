"""Shared attention-item builders for equipment rounds.

Each equipment domain reports the same three buckets — isolated units
(high), overdue tests (medium) and a reported faulty part (low) — and
every round module used to copy the same three loops per domain. The
bucket table below is the only per-domain data; the loop lives here.
An entry already isolated is not repeated in the lower buckets.
"""

from typing import cast

from .entries import Record

Item = Record
# (report bucket key, severity, message suffix after "<label> <code>";
# the suffix may embed {field} placeholders filled from the entry)
Bucket = tuple[str, str, str]


def add_item(
    items: list[Item], severity: str, area: str, message: str, entity_id: object = None
) -> None:
    # Callers pass the report entry's id value as stored; the int
    # normalisation every call site used to repeat lives here once.
    items.append(
        {
            "severity": severity,
            "area": area,
            "message": message,
            "entity_id": int(cast(int, entity_id)) if entity_id is not None else None,
        }
    )


class ItemAdder:
    """Bound adder: add(severity, area, message, id) or add.high(area, ...)."""

    def __init__(self, items: list[Item]) -> None:
        self._items = items

    def __call__(self, severity: str, area: str, message: str, entity_id: object = None) -> None:
        add_item(self._items, severity, area, message, entity_id)

    def high(self, area: str, message: str, entity_id: object = None) -> None:
        self("high", area, message, entity_id)

    def medium(self, area: str, message: str, entity_id: object = None) -> None:
        self("medium", area, message, entity_id)

    def low(self, area: str, message: str, entity_id: object = None) -> None:
        self("low", area, message, entity_id)


def item_adder(items: list[Item]) -> ItemAdder:
    """Return an adder bound to ``items`` (replaces per-round copies)."""
    return ItemAdder(items)


def equipment_attention(
    items: list[Item],
    report: Record,
    *,
    area: str,
    label: str,
    id_key: str,
    buckets: tuple[Bucket, ...],
    isolated_status: str = "out_of_service",
    no_skip: tuple[str, ...] = (),
    skip_flags: tuple[tuple[str, str], ...] = (),
    skip_statuses: tuple[tuple[str, tuple[str, ...]], ...] = (),
    skip_unless_flags: tuple[tuple[str, str], ...] = (),
) -> None:
    """Append attention items for one equipment domain report.

    Buckets named in ``no_skip`` keep isolated entries too (the
    round-30 sewage degraded bucket historically did). Earlier rounds
    also skip a bucket entry when a derived flag is set (round-27 CCTV
    check-overdue after a short-retention finding), when its status is
    one of a declared set (round-28 aircon service-overdue while
    poor-cooling), or unless a derived flag holds (round-26
    defibrillator check-overdue only while ready). The label may embed
    ``{field}`` placeholders filled from the entry (round-26 fridges
    name their kind).
    """
    for key, severity, suffix in buckets:
        for entry in report[key]:
            if key != isolated_status and key not in no_skip and entry["status"] == isolated_status:
                continue
            if entry["status"] in dict(skip_statuses).get(key, ()):
                continue
            if any(entry.get(flag) for bucket, flag in skip_flags if bucket == key):
                continue
            if any(not entry.get(flag) for bucket, flag in skip_unless_flags if bucket == key):
                continue
            add_item(
                items,
                severity,
                area,
                f"{label.format_map(entry)} {entry['code']} {suffix.format_map(entry)}",
                int(entry[id_key]),
            )
