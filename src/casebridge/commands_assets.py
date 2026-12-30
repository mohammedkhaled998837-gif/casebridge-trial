"""Round-13 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import assets, cpd, data_protection, insurance
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (cpd, """
        cpd-requirement-add: add a CPD requirement for a staff role and period
        cpd-requirement-retire: retire a CPD requirement with a reason
        cpd-requirement-list: list CPD requirements with per-staff progress
        cpd-activity-log: log a staff development activity
        cpd-activity-decide: verify/reject a CPD activity (supervisor, never self)
        cpd-activity-list: list CPD activities
        cpd-goal-add: add a staff development goal
        cpd-goal-resolve: achieve/miss/drop a development goal with evidence
        cpd-goal-list: list development goals
        report-cpd: CPD compliance, pending verification and overdue goals
        """),
    (assets, """
        asset-add: register an equipment asset | keep purchase_cents
        asset-assign: assign an in-stock asset to a staff member
        asset-return: return an assigned asset to stock
        asset-transition: repair/lost/found/dispose an asset (disposal approved)
        asset-service=record_service: record servicing and the next service date
        asset-list: list assets with service/warranty flags
        asset-audit-create: open a stocktake over all live assets
        asset-audit-check=check_audit_item: check a stocktake item seen/missing/damaged
        asset-audit-resolve: complete (all checked) or cancel a stocktake
        asset-audit-list: list stocktakes with discrepancies
        report-assets: asset custody, servicing, warranty and stocktake posture
        """),
    (data_protection, """
        data-request-add: log a data-protection rights request | keep due_days
        data-request-assign: assign a data request to a staff member
        data-request-verify-identity=verify_identity: record identity verification for a data
          request
        data-request-extend: extend a data request before its deadline
        data-request-transition: progress/complete/refuse/withdraw a data request
        data-request-list: list data requests with deadline posture
        data-breach-add: log a personal-data breach (summary never exports) | keep affected_count
        data-breach-transition: contain/investigate/notify/close a breach
        data-breach-action-add: add a breach follow-up action
        data-breach-action-resolve: complete/drop a breach action with evidence
        data-breach-list: list breaches (metadata only, no summaries)
        report-data-protection: request deadlines and breach notification posture
        """),
    (insurance, """
        insurance-policy-add: add a draft insurance policy
        | keep premium_cents,excess_cents,coverage_cents,renewal_notice_days | exclude supersedes_id
        insurance-policy-renew: draft a renewal inheriting cover terms
        insurance-policy-transition: activate/lapse/cancel an insurance policy
        insurance-policy-list: list insurance policies with renewal posture
        insurance-claim-add: record a claim against a policy
        insurance-claim-transition: review/approve/decline/settle/withdraw a claim
        insurance-claim-list: list insurance claims
        report-insurance: cover gaps, renewals and claim posture
        """),
)
# fmt: on
