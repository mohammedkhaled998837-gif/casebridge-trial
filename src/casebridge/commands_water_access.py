"""Round-23 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import access_equipment, dse, emergency_lighting, water_safety
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (water_safety, """
        water-outlet-add: register a water outlet for flushing checks
        water-check=record_check: record a flush and temperature check
        water-outlet-retire: retire a water outlet
        water-list=list_outlets: list water outlets with derived flush due dates
        water-check-list: list checks for one outlet
        report-water: overdue, out-of-service and due-soon outlets
        """),
    (emergency_lighting, """
        emergency-light-add: register an emergency light
        emergency-light-test=record_test: record a functional or duration test
        emergency-light-retire: retire an emergency light
        emergency-light-list: list emergency lights with test due dates
        emergency-light-test-list: list tests for one light
        report-emergency-lighting: overdue and out-of-service lights
        """),
    (dse, """
        dse-assessment-add: record a workstation assessment
        dse-action-add: raise an action from an assessment
        dse-action-complete: complete a DSE action
        dse-action-cancel: cancel a DSE action with a reason
        dse-assessment-list: list workstation assessments
        dse-action-list: list DSE actions
        report-dse: never assessed, review overdue, overdue actions
        """),
    (access_equipment, """
        access-equipment-add: register access equipment
        access-inspection=record_inspection: record an access equipment inspection
        access-equipment-retire: retire access equipment
        access-equipment-list: list access equipment with inspection due dates
        access-inspection-list: list inspections for one item
        report-access: overdue, quarantined and due-soon equipment
        """),
)
# fmt: on
