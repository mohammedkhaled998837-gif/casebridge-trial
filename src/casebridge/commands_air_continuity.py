"""Round-25 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import air_quality, continuity, gritting, pest_control
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (pest_control, """
        pest-contract-add: register a pest control contract
        pest-visit=record_visit: record a pest control visit
        | rename recommendations_outstanding>recommendations_done | negate recommendations_done
        pest-contract-end: end a pest contract
        pest-contract-list: list contracts with derived visit due dates
        pest-visit-list: list visits for one contract
        report-pest: in-treatment and visit-overdue contracts
        """),
    (gritting, """
        salt-store-add: register a gritting salt store | keep minimum_kg
        salt-restock=restock: restock a salt store
        gritting-run=record_run: record a gritting run drawing down stock
        salt-store-close: close a salt store
        salt-store-list: list salt stores with stock levels
        gritting-run-list: list runs for one store
        report-gritting: below-minimum and empty salt stores
        """),
    (air_quality, """
        air-monitor-add: register a CO2 air monitor
        air-reading=record_reading: record a CO2 reading judged by band
        air-monitor-calibrate=calibrate: record monitor calibration
        air-monitor-retire: retire an air monitor
        air-monitor-list: list monitors with latest band
        air-reading-list: list readings for one monitor
        report-air: poor air and calibration-overdue monitors
        """),
    (continuity, """
        continuity-exercise=record_exercise: record a continuity exercise
        continuity-action-add: add a follow-up action
        continuity-action-complete: complete a follow-up action
        continuity-action-drop: drop a follow-up action
        continuity-exercise-list: list continuity exercises
        continuity-action-list: list follow-up actions
        report-continuity: open and overdue continuity actions
        """),
)
# fmt: on
