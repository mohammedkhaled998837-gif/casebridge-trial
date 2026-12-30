"""Planning command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import digital, premises, risks, strategy
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (strategy, """
        plan-create: create a strategic plan
        plan-transition: activate/complete/archive a plan | optional status
        plan-list: list strategic plans
        objective-add: add an objective to a plan
        objective-update: update objective status/progress
        kpi-add: add a KPI | floats target_value,baseline_value
        kpi-measure=record_measurement: record a KPI measurement period | floats value
        kpi-retire: retire a KPI
        kpi-list: list KPIs with attainment
        report-strategy: plan objectives and KPI RAG
        """),
    (risks, """
        risk-add: add a risk to the register
        risk-reassess: record residual risk score
        risk-close: close a risk (actions must be done)
        risk-action-add: add a mitigation action
        risk-action-complete: complete/drop a mitigation action
        risk-list: list risks by score
        report-risks=risk_report: risk register with overdue reviews/actions
        """),
    (premises, """
        premises-add: add premises
        premises-list: list premises
        premises-deactivate: deactivate premises with no open jobs
        premises-check-schedule: schedule a statutory check
        premises-check-complete: complete a check, optionally schedule next
        maintenance-report=report_job: report a maintenance job
        maintenance-transition=transition_job: schedule/complete/cancel a job | optional status
        report-facilities: checks, jobs, leases and costs
        """),
    (digital, """
        digital-session-schedule: schedule a digital inclusion session
        digital-session-transition: mark session held/cancelled | optional status
        digital-book=book_attendee: book an attendee
        digital-attendance=record_attendance: record attendance/skill/device loan
        | rename absent>attended | negate attended | text device_id
        digital-device-return: record a device return
        digital-session-list: list digital sessions
        report-digital: attendance and skill-gain aggregates
        """),
)
# fmt: on
