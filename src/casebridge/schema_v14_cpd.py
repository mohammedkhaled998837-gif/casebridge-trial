"""Schema migration v14: CPD, assets, data protection, insurance.

Operations only. CPD records staff development against clinic-set
requirements; it does not certify professional competence. The asset
register tracks clinic equipment and stocktakes. Data-protection
records coordinate rights requests and breach handling; breach
summaries and requester names never export as a CSV register.
Insurance records cover and claims in integer cents."""

from .table_spec import Table, migrations, parse_tables

TABLES_V14: tuple[Table, ...] = parse_tables(
    """
cpd_requirements private=retire_reason,note
  role! title! starts_on! ends_on! required_minutes# owner_staff_id>@staff? status=active
    retire_reason= note=
  index idx_cpd_requirements(role, status, ends_on)
cpd_activities private=evidence_ref,decision_note
  staff_id>@staff requirement_id>@cpd_requirements? title! category=professional_practice
    provider= occurred_on! minutes# evidence_ref= status=logged verified_by_staff_id>@staff?
    decided_on decision_note=
  index idx_cpd_activities(staff_id, status, occurred_on)
  index idx_cpd_activities_req(requirement_id, status)
cpd_goals private=description,evidence
  staff_id>@staff supervisor_staff_id>@staff? title! description= due_on! status=open evidence=
    resolved_on
  index idx_cpd_goals(staff_id, status, due_on)
assets private=serial,note
  tag!u name! category=other serial= location= custodian_staff_id>@staff? status=in_stock
    condition=good acquired_on purchase_cents#0 warranty_until service_due_on last_service_on
    note=
  index idx_assets(status, category, service_due_on)
  index idx_assets_custodian(custodian_staff_id, status)
asset_events no_register
  asset_id>@assets kind! staff_id>@staff? approved_by_staff_id>@staff? event_on! note=
  index idx_asset_events(asset_id, event_on, id)
asset_audits
  title! lead_staff_id>@staff started_on! due_on! status=open completed_on note=
  index idx_asset_audits(status, due_on)
asset_audit_items
  audit_id>@asset_audits asset_id>@assets result=pending checked_on note=
  index idx_asset_audit_items(audit_id, result)
  constraint UNIQUE (audit_id, asset_id)
data_requests private=requester_name,identity_method,extension_reason,outcome_note
  reference!u kind! requester_name! person_id>@persons? received_on! due_on! status=received
    assigned_staff_id>@staff? identity_verified_on identity_method= extension_days#0
    extension_reason= completed_on outcome_note=
  index idx_data_requests(status, due_on)
data_breaches private=summary,containment_note,root_cause
  reference!u category=other severity=medium summary! occurred_on discovered_on! regulator_due_on!
    affected_count#0 status=reported owner_staff_id>@staff? containment_note= contained_on
    regulator_notified_on subjects_notified_on root_cause= closed_on
  index idx_data_breaches(status, severity, regulator_due_on)
breach_actions private=evidence
  breach_id>@data_breaches title! owner_staff_id>@staff? due_on! status=open evidence=
    completed_on
  index idx_breach_actions(breach_id, status, due_on)
insurance_policies
  insurer! policy_ref!u cover_type! starts_on! ends_on! premium_cents#0 excess_cents#0
    coverage_cents#0 renewal_notice_days#30 owner_staff_id>@staff? status=draft
    supersedes_id>@insurance_policies? note=
  index idx_insurance_policies(cover_type, status, ends_on)
insurance_claims private=decision_note,note
  policy_id>@insurance_policies claim_ref! title! incident_on! reported_on! amount_claimed_cents#
    amount_settled_cents#? status=reported handler_staff_id>@staff? decision_note= settled_on
    note=
  index idx_insurance_claims(policy_id, status, reported_on)
  constraint UNIQUE (policy_id, claim_ref)
"""
)


MIGRATIONS_14: dict[int, list[str]] = {14: migrations(TABLES_V14)}
