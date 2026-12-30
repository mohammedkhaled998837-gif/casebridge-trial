"""equipment_attention: bucket order, severities, isolated de-duplication."""

from __future__ import annotations

from casebridge.attention_common import Item, equipment_attention, item_adder

BUCKETS = (
    ("out_of_service", "high", "is out of service"),
    ("test_overdue", "medium", "test is overdue"),
    ("gauge_faulty", "low", "gauge failed its latest test"),
)


def _report() -> dict[str, list[dict[str, object]]]:
    return {
        "out_of_service": [{"code": "WC-1", "status": "out_of_service", "unit_id": 1}],
        "test_overdue": [
            {"code": "WC-1", "status": "out_of_service", "unit_id": 1},
            {"code": "WC-2", "status": "in_use", "unit_id": 2},
        ],
        "gauge_faulty": [{"code": "WC-2", "status": "in_use", "unit_id": 2}],
    }


def test_buckets_severities_and_isolated_skip() -> None:
    items: list[Item] = []
    equipment_attention(
        items,
        _report(),
        area="water_coolers",
        label="water cooler",
        id_key="unit_id",
        buckets=BUCKETS,
    )
    assert items == [
        {
            "severity": "high",
            "area": "water_coolers",
            "message": "water cooler WC-1 is out of service",
            "entity_id": 1,
        },
        {
            "severity": "medium",
            "area": "water_coolers",
            "message": "water cooler WC-2 test is overdue",
            "entity_id": 2,
        },
        {
            "severity": "low",
            "area": "water_coolers",
            "message": "water cooler WC-2 gauge failed its latest test",
            "entity_id": 2,
        },
    ]


def test_custom_isolated_status() -> None:
    items: list[Item] = []
    report = {
        "not_ready": [{"code": "G-1", "status": "not_ready", "unit_id": 7}],
        "fuel_low": [{"code": "G-1", "status": "not_ready", "unit_id": 7}],
    }
    equipment_attention(
        items,
        report,
        area="generators",
        label="generator",
        id_key="unit_id",
        buckets=(
            ("not_ready", "high", "is not ready after its latest test"),
            ("fuel_low", "low", "fuel is below the reserve floor"),
        ),
        isolated_status="not_ready",
    )
    assert [item["severity"] for item in items] == ["high"]


def test_dynamic_suffix_filled_from_entry() -> None:
    # Regression: lightning compressors low-fuel message carries the live percentage;
    # the bucket-table transform once truncated it at the parenthesis.
    items: list[Item] = []
    report = {
        "low_fuel": [{"code": "FT-1", "status": "in_use", "tank_id": 3, "latest_level_pct": 12}]
    }
    equipment_attention(
        items,
        report,
        area="fuel_tanks",
        label="fuel tank",
        id_key="tank_id",
        buckets=(
            ("low_fuel", "medium", "level is at or below its reserve ({latest_level_pct} percent)"),
        ),
    )
    assert items[0]["message"] == ("fuel tank FT-1 level is at or below its reserve (12 percent)")


def test_no_skip_bucket_keeps_isolated() -> None:
    items: list[Item] = []
    report = {
        "out_of_service": [{"code": "S-1", "status": "out_of_service", "unit_id": 3}],
        "degraded": [{"code": "S-1", "status": "out_of_service", "unit_id": 3}],
        "check_overdue": [{"code": "S-1", "status": "out_of_service", "unit_id": 3}],
    }
    equipment_attention(
        items,
        report,
        area="sewage_pumps",
        label="station",
        id_key="unit_id",
        buckets=(
            ("out_of_service", "high", "is out of service"),
            ("degraded", "medium", "is degraded"),
            ("check_overdue", "low", "check is overdue"),
        ),
        no_skip=("degraded",),
    )
    assert [item["message"] for item in items] == [
        "station S-1 is out of service",
        "station S-1 is degraded",
    ]


def test_item_adder_binds_items() -> None:
    items: list[Item] = []
    add = item_adder(items)
    add.low("donations", "unthanked")
    add.high("donations", "overdue", 4)
    add.medium("donations", "pending", 5)
    severity = "low"
    add(severity, "donations", "dynamic", 6)
    # Stored id values normalise to int centrally, as int(entry["id"])
    # at every call site used to.
    add.high("donations", "stored id", "7")
    assert items == [
        {"severity": "low", "area": "donations", "message": "unthanked", "entity_id": None},
        {"severity": "high", "area": "donations", "message": "overdue", "entity_id": 4},
        {"severity": "medium", "area": "donations", "message": "pending", "entity_id": 5},
        {"severity": "low", "area": "donations", "message": "dynamic", "entity_id": 6},
        {"severity": "high", "area": "donations", "message": "stored id", "entity_id": 7},
    ]
