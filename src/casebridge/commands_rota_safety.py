"""Round-15 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import backups, onboarding, rota, safety
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (rota, """
        rota-period-add: add a draft duty rota period | keep required_per_day
        | required max_period_days
        | help_text max_period_days=clinic's own longest rota period in days
        rota-period-transition: publish/close/cancel a rota period
        rota-period-clone: clone a rota period's shifts to new dates (draft)
        | required max_period_days,max_shift_minutes
        | help_text max_period_days=clinic's own longest rota period in days
        | help_text max_shift_minutes=clinic's own longest shift in minutes
        rota-period-list: list rota periods with coverage gaps
        rota-shift-add: add a shift (overlap and rest checked)
        | required max_shift_minutes
        | help_text max_shift_minutes=clinic's own longest shift in minutes
        rota-shift-cancel: cancel a rota shift
        rota-shift-list: list rota shifts
        rota-swap-request: request a shift swap on a published rota
        rota-swap-decide: approve/reject a swap (supervisor, never a party)
        rota-swap-cancel: cancel a pending swap request
        report-rota: rota coverage, gaps, stale drafts and pending swaps
        """),
    (onboarding, """
        onboarding-start: start onboarding with the standard induction checklist
        onboarding-task-add: add a custom onboarding task | rename optional>mandatory
        | negate mandatory
        onboarding-task-complete: complete an onboarding task with evidence
        onboarding-task-waive: waive a task (supervisor/coordinator, with reason)
        onboarding-review-schedule: schedule a probation review
        onboarding-reviews-auto=schedule_standard_reviews: schedule standard day-30/60/final
          reviews
        onboarding-review-complete: record a probation review outcome
        onboarding-complete: complete onboarding (tasks settled, final review passed)
        onboarding-withdraw: withdraw an onboarding case with a reason
        onboarding-list=list_cases: list onboarding cases with task posture
        report-onboarding: overdue tasks/reviews and probation deadlines
        """),
    (safety, """
        safety-incident-report: report a workplace safety incident or near miss
        safety-incident-assign=assign_investigator: assign an investigator (never the reporter)
        safety-external-report=record_external_report: record that the flagged external report was
          made
        safety-action-add: add a corrective action to an incident
        safety-action-complete: complete (or cancel) a corrective action
        safety-incident-transition: move an incident through investigation to closure
        safety-incident-list: list safety incidents
        report-safety: safety triage, overdue actions and aggregates
        | required critical_triage_days,high_triage_days,medium_triage_days,low_triage_days
        | help_text critical_triage_days=clinic's own critical triage target in days
        | help_text high_triage_days=clinic's own high triage target in days
        | help_text medium_triage_days=clinic's own medium triage target in days
        | help_text low_triage_days=clinic's own low triage target in days
        """),
    (backups, """
        backup-job-add: add a backup job for an IT system
        | keep retention_days,restore_test_interval_days
        backup-job-transition: pause/resume/retire a backup job
        backup-run-record: record a backup run outcome | keep size_bytes,duration_minutes
        backup-restore-test=record_restore_test: record a restore test (tester is not the job
          owner)
        | keep duration_minutes,records_verified
        backup-job-list: list backup jobs with staleness and restore posture
        | keep stale_after_days
        | help_text stale_after_days=clinic's own stale-after target in days; omitted = not assessed
        backup-run-list: list backup runs
        backup-prune-report=prune_report: runs past retention with reclaimable bytes (report only)
        report-backups: stale/failing jobs, restore tests due, uncovered systems
        | keep stale_after_days
        | help_text stale_after_days=clinic's own stale-after target in days
        """),
)
# fmt: on
