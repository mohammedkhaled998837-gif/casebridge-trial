"""Round-table and declared-command registries keep declaration order."""

from casebridge.command_registry import DECLARED_COMMANDS
from casebridge.table_registry import DECLARED_TABLES, TRANSFER_ORDER_V15

FIRST_TABLES = (
    "involvement_panels equality_profiles education_modules probono_members "
    "staff_absences cpd_requirements fundraising_appeals rota_periods rooms "
    "petty_floats transport_batches translation_jobs visitor_visits "
    "fire_equipment pat_appliances water_outlets asbestos_materials pest_contracts"
).split()

FIRST_COMMANDS = (
    "init volunteer-add outreach-location-add plan-create outcome-add "
    "panel-create equality-profile-set education-module-create "
    "probono-member-add absence-request cpd-requirement-add appeal-add "
    "rota-period-add room-add petty-float-add transport-batch-add "
    "translation-job-add visitor-sign-in fire-equipment-add "
    "pat-appliance-add water-outlet-add asbestos-material-add pest-contract-add"
).split()


def test_declared_tables_cover_versions_9_to_26_in_order() -> None:
    assert [tables[0].name for tables in DECLARED_TABLES] == FIRST_TABLES
    assert DECLARED_TABLES[-1][-1].name == "continuity_actions"
    # donations timesheets (index 6) is the only era with a transfer insert order;
    # pin it exactly, foreign keys first.
    assert TRANSFER_ORDER_V15 == (
        "fundraising_appeals",
        "donors",
        "donation_pledges",
        "donations",
        "timesheets",
        "time_entries",
        "matter_disbursements",
        "client_expense_claims",
        "it_systems",
        "system_access_grants",
        "access_reviews",
        "access_review_items",
    )
    assert set(TRANSFER_ORDER_V15) == {table.name for table in DECLARED_TABLES[6]}


def test_declared_commands_eras_then_declared() -> None:
    assert [group[0].name for group in DECLARED_COMMANDS] == FIRST_COMMANDS
