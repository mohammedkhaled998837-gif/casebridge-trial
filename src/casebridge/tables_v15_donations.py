"""Schema migration v15: donations, timesheets, disbursements, IT access.

Operations only. Donations record money the clinic receives outside
grant funding (donor names and contact details never export as a CSV
register). Timesheets record staff hours for payroll preparation;
they do not calculate pay. Disbursements and client expense claims
track case costs and reimbursements in integer cents. The IT register
records systems, licence seats and who holds access; passwords and
secrets are never stored.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below. The refund day
(refunded_on, v45), the payment-reversal day (payment_reversed_on,
v46) and the decision-reversal columns (decision_reversed_on,
reversed_decision, v49) are not declared here: they arrived as
later ALTERs, so this v15 step stays as it was; their register and
transfer columns are declared explicitly beside those derivations.
"""

from .table_spec import Table, parse_tables

TABLES_V15: tuple[Table, ...] = parse_tables(
    """
fundraising_appeals
  code!u title! target_cents#0 starts_on! ends_on! restricted#0 owner_staff_id>@staff?
    status=draft note=
  index idx_appeals(status, ends_on)
donors private=name,contact,note
  name! kind=individual contact= consent_to_contact#0 anonymous#0 status=active note=
  index idx_donors(status, kind)
donations private=refund_reason,note
  donor_id>@donors? appeal_id>@fundraising_appeals? pledge_id>@donation_pledges? reference=
    amount_cents# received_on! method=bank_transfer restriction=unrestricted gift_aid_declared#0
    status=received thanked_on refund_reason= note=
  index idx_donations(status, received_on)
  index idx_donations_appeal(appeal_id, status)
  index idx_donations_donor(donor_id, received_on)
donation_pledges
  donor_id>@donors appeal_id>@fundraising_appeals? amount_cents# frequency=monthly starts_on!
    next_due_on! instalments_total#? instalments_paid#0 status=active note=
  index idx_pledges(status, next_due_on)
timesheets private=decision_note
  staff_id>@staff week_start_on! contracted_minutes#0 status=draft submitted_on
    decided_by_staff_id>@staff? decided_on decision_note= locked_on
  index idx_timesheets(status, week_start_on)
  constraint UNIQUE (staff_id, week_start_on)
time_entries
  timesheet_id>@timesheets work_date! category=casework matter_id>@matters? minutes# note=
  index idx_time_entries(timesheet_id, work_date)
  index idx_time_entries_matter(matter_id, work_date)
matter_disbursements private=description,payee,decision_note,note
  matter_id>@matters category=other description! payee= amount_cents# incurred_on!
    requested_by_staff_id>@staff status=requested approved_by_staff_id>@staff? decided_on
    decision_note= paid_on
    recovered_cents#0 recovery_due_on note=
  index idx_disbursements(status, incurred_on)
  index idx_disbursements_matter(matter_id, status)
client_expense_claims private=description,receipt_ref,decision_note,note
  person_id>@persons matter_id>@matters? category=travel description! amount_cents# expense_on!
    receipt_ref= status=submitted decided_by_staff_id>@staff? decided_on decision_note= paid_on
    note=
  index idx_expense_claims(status, expense_on)
it_systems private=name_key,note
  name! name_key!u vendor= category=other owner_staff_id>@staff? criticality=standard
    licence_seats#0 licence_renewal_on annual_cost_cents#0 review_interval_days#90 last_review_on
    status=active note=
  index idx_it_systems(status, licence_renewal_on)
system_access_grants private=revoke_reason,note
  system_id>@it_systems staff_id>@staff access_level=standard granted_on!
    granted_by_staff_id>@staff? expires_on status=active revoked_on revoke_reason= note=
  index idx_access_grants(system_id, status)
  index idx_access_grants_staff(staff_id, status)
access_reviews private=outcome_note
  system_id>@it_systems reviewer_staff_id>@staff due_on! status=open completed_on outcome_note=
  index idx_access_reviews(status, due_on)
access_review_items
  review_id>@access_reviews grant_id>@system_access_grants decision=pending decided_on note=
  index idx_access_review_items(review_id, decision)
  constraint UNIQUE (review_id, grant_id)
"""
)

# Historical foreign-key insert order differs from schema order.
TRANSFER_ORDER_V15: tuple[str, ...] = tuple(
    "fundraising_appeals donors donation_pledges donations timesheets time_entries "
    "matter_disbursements client_expense_claims it_systems system_access_grants "
    "access_reviews access_review_items".split()
)
