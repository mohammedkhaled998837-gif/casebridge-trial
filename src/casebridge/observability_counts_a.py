"""Declared health counts for rounds 11-15, in report order."""

from .observability_common import count_rows

COUNTS_11_15: dict[int, tuple[str, ...]] = {
    11: count_rows(
        """
        active_probono_members: probono_members WHERE @active
        open_probono_placements: probono_placements WHERE @offered+accepted
        stale_probono_offers: probono_placements WHERE @offered AND offered_on < date('now', '-14
          days')
        open_limitation_entries: limitation_entries WHERE @open
        overdue_limitation_entries: limitation_entries WHERE @open AND key_date < @today
        open_complaints: complaints WHERE @received+acknowledged+investigating+escalated
        overdue_complaint_actions: complaint_actions WHERE @open+in_progress AND due_on < @today
        open_grant_milestones: grant_milestones WHERE @pending+in_progress+submitted
        overdue_grant_milestones: grant_milestones WHERE @pending+in_progress+submitted AND due_on
          < @today
        milestones_awaiting_verification: grant_milestones WHERE @submitted
        """
    ),
    12: count_rows(
        """
        pending_absence_requests: staff_absences WHERE @requested
        currently_absent_staff: staff_absences WHERE @approved AND starts_on <= @today AND ends_on
          >= @today
        uncovered_absences: staff_absences WHERE @approved AND cover_staff_id IS NULL AND ends_on
          >= @today AND starts_on <= date('now', '+30 days')
        overdue_handover_items: absence_handover_items WHERE @open AND due_on < @today
        open_correspondence_items: correspondence_items WHERE @logged+assigned+awaiting_response
        overdue_correspondence_responses: correspondence_items WHERE
          @logged+assigned+awaiting_response AND response_due_on < @today
        unassigned_inbound_correspondence: correspondence_items WHERE direction = 'inbound' AND
          assigned_staff_id IS NULL AND @logged+assigned+awaiting_response
        active_policies: policies WHERE @active
        policies_review_overdue: policies WHERE @active AND review_due_on < @today
        active_suppliers: suppliers WHERE @active
        active_supplier_contracts: supplier_contracts WHERE @active+notice_given
        purchase_orders_awaiting_approval: purchase_orders WHERE @draft
        unpaid_supplier_invoices: supplier_invoices WHERE @received+approved
        overdue_supplier_invoices: supplier_invoices WHERE @received+approved AND due_on < @today
        """
    ),
    13: count_rows(
        """
        active_cpd_requirements: cpd_requirements WHERE @active
        cpd_activities_pending_verification: cpd_activities WHERE @logged
        open_cpd_goals: cpd_goals WHERE @open
        overdue_cpd_goals: cpd_goals WHERE @open AND due_on < @today
        live_assets: assets WHERE @!disposed
        assigned_assets: assets WHERE @assigned
        lost_assets: assets WHERE @lost
        assets_service_overdue: assets WHERE @!disposed AND service_due_on < @today
        open_asset_audits: asset_audits WHERE @open
        unchecked_asset_audit_items: asset_audit_items i JOIN asset_audits a ON a.id = i.audit_id
          WHERE a.@open AND i.result = 'pending'
        open_data_requests: data_requests WHERE @received+identity_pending+in_progress
        overdue_data_requests: data_requests WHERE @received+identity_pending+in_progress AND
          due_on < @today
        open_data_breaches: data_breaches WHERE @!closed
        breaches_regulator_overdue: data_breaches WHERE @!closed AND regulator_notified_on IS NULL
          AND regulator_due_on < @today
        overdue_breach_actions: breach_actions WHERE @open AND due_on < @today
        active_insurance_policies: insurance_policies WHERE @active AND starts_on <= @today
          AND ends_on >= @today
        insurance_renewals_due: insurance_policies WHERE @active AND ends_on >= @today AND ends_on
          <= date('now', '+' || renewal_notice_days || ' days')
        expired_active_insurance_policies: insurance_policies WHERE @active AND ends_on < @today
        open_insurance_claims: insurance_claims WHERE @reported+under_review+approved
        """
    ),
    14: count_rows(
        """
        active_appeals: fundraising_appeals WHERE @active
        pending_donations: donations WHERE @pending
        unthanked_donations: donations WHERE @received AND donor_id IS NOT NULL AND thanked_on IS
          NULL
        active_pledges: donation_pledges WHERE @active
        overdue_pledges: donation_pledges WHERE @active AND next_due_on < @today
        timesheets_awaiting_decision: timesheets WHERE @submitted
        draft_timesheets: timesheets WHERE @draft+rejected
        disbursements_awaiting_decision: matter_disbursements WHERE @requested
        approved_unpaid_disbursements: matter_disbursements WHERE @approved
        recovery_overdue_disbursements: matter_disbursements WHERE @paid AND recovered_cents <
          amount_cents AND recovery_due_on < @today
        expense_claims_awaiting_decision: client_expense_claims WHERE @submitted
        active_it_systems: it_systems WHERE @active
        it_licence_renewals_overdue: it_systems WHERE @active AND licence_renewal_on IS NOT NULL
          AND licence_renewal_on < @today
        active_access_grants: system_access_grants WHERE @active
        admin_access_grants: system_access_grants WHERE @active AND access_level = 'admin'
        inactive_staff_access_grants: system_access_grants g JOIN staff s ON s.id = g.staff_id
          WHERE g.@active AND s.active = 0
        expiry_overdue_access_grants: system_access_grants WHERE @active AND expires_on IS NOT
          NULL AND expires_on < @today
        open_access_reviews: access_reviews WHERE @open
        overdue_access_reviews: access_reviews WHERE @open AND due_on < @today
        """
    ),
    15: count_rows(
        """
        published_rota_periods: rota_periods WHERE @published
        draft_rota_periods: rota_periods WHERE @draft
        pending_rota_swaps: rota_swaps WHERE @requested
        open_onboarding_cases: onboarding_cases WHERE @in_progress+extended
        overdue_onboarding_tasks: onboarding_tasks t JOIN onboarding_cases c ON c.id = t.case_id
          WHERE t.@pending AND t.due_on < @today AND c.@in_progress+extended
        probation_overdue_cases: onboarding_cases WHERE @in_progress+extended AND
          probation_ends_on < @today
        overdue_probation_reviews: probation_reviews WHERE @scheduled AND due_on < @today
        open_safety_incidents: safety_incidents WHERE @!closed
        overdue_safety_actions: safety_actions WHERE @open+in_progress AND due_on < @today
        safety_external_outstanding: safety_incidents WHERE external_report_required = 1 AND
          external_reported_on IS NULL
        active_backup_jobs: backup_jobs WHERE @active
        backup_jobs_never_succeeded: backup_jobs j WHERE j.@active AND NOT EXISTS
          (SELECT 1 FROM backup_runs r WHERE r.job_id = j.id AND r.@success)
        failed_backup_runs_7d: backup_runs WHERE @failed AND started_on >= date('now', '-7 days')
        restore_tests_due: backup_jobs j WHERE j.@active AND NOT EXISTS (SELECT 1 FROM
          restore_tests t WHERE t.job_id = j.id AND t.@passed AND t.tested_on >= date('now', '-' ||
          j.restore_test_interval_days || ' days'))
        unencrypted_backup_jobs: backup_jobs WHERE @active AND encrypted = 0
        systems_without_backup: it_systems s WHERE s.@active AND NOT EXISTS (SELECT 1 FROM
          backup_jobs j WHERE j.system_id = s.id AND j.@active)
        """
    ),
}
