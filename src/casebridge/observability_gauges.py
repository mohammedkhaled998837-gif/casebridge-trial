"""Prometheus gauge specifications: one ``key: help`` row per line.

The metric name is ``casebridge_`` plus the health key.
"""

from .observability_common import gauge_rows

GAUGES: tuple[tuple[str, str], ...] = gauge_rows(
    """
upcoming_outreach_visits: Planned/confirmed outreach visits ahead.
open_qa_reviews: QA reviews not yet closed.
overdue_qa_actions: Corrective QA actions past due.
open_safeguarding_incidents: Safeguarding incidents not yet closed (count only).
overdue_governance_decisions: Approved board decisions past implementation due date.
open_risks: Risks not yet closed.
overdue_premises_checks: Statutory premises checks past due.
devices_out: Loaned devices not yet returned.
overloaded_staff: Staff over caseload capacity.
active_mous: Partnership MOUs currently active.
open_interpreter_feedback: Interpreter feedback items awaiting resolution.
active_panels: Involvement panels currently active.
unanswered_recommendations: Panel recommendations awaiting a response.
open_applications: Recruitment applications not yet decided.
overdue_volunteer_checks: Volunteer checks past their due date.
unpublished_annual_reports: Annual reports not yet published.
consented_equality_profiles: Equality profiles with live consent (count only).
open_equality_actions: Equality actions not yet done.
active_language_plans: Language access plans currently active.
language_provision_gaps: Language provisions flagged as gaps.
open_language_requests: Language requests awaiting fulfilment.
unmet_language_requests: Language requests recorded unmet.
active_supervision_arrangements: Casework supervision arrangements currently active.
open_supervision_actions: Supervision actions not yet done.
overdue_supervision_actions: Supervision actions past due.
open_funder_packs: Funder reporting packs not yet submitted/accepted.
overdue_funder_packs: Funder reporting packs past due.
open_funder_queries: Funder queries awaiting response.
upcoming_education_sessions: Planned/confirmed education sessions ahead.
education_waitlisted: Education registrations on a waitlist.
education_modules_review_overdue: Active education modules past review date.
active_pathways: Referral pathways currently active.
pathway_uses_in_progress: Pathway uses not yet completed.
pathways_review_overdue: Active pathways past review date.
active_journey_maps: Client journey maps currently active.
open_journey_pain_points: Journey pain points not yet resolved.
overdue_journey_pain_points: Journey pain points past due.
accreditation_cycles_in_progress: Accreditation cycles not yet decided.
open_accreditation_actions: Accreditation corrective actions open.
overdue_accreditation_actions: Accreditation actions past due.
active_probono_members: Pro bono panel members currently active.
open_probono_placements: Pro bono placements offered or accepted.
stale_probono_offers: Pro bono offers unanswered for over 14 days.
open_limitation_entries: Limitation diary entries still open.
overdue_limitation_entries: Open limitation diary entries past their key date.
open_complaints: Complaints not yet responded to or closed.
overdue_complaint_actions: Complaint learning actions past due.
open_grant_milestones: Grant milestones not yet verified or waived.
overdue_grant_milestones: Open grant milestones past due.
milestones_awaiting_verification: Submitted grant milestones awaiting verification.
pending_absence_requests: Absence requests awaiting a decision.
currently_absent_staff: Staff currently on approved absence.
uncovered_absences: Approved absences in the next 30 days without cover.
overdue_handover_items: Handover items past due.
open_correspondence_items: Correspondence items still being handled.
overdue_correspondence_responses: Correspondence responses past due.
unassigned_inbound_correspondence: Inbound correspondence without an assignee.
active_policies: Policies currently in force.
policies_review_overdue: Active policies past review date.
active_suppliers: Suppliers currently active.
active_supplier_contracts: Supplier contracts active or under notice.
purchase_orders_awaiting_approval: Draft purchase orders awaiting approval.
unpaid_supplier_invoices: Supplier invoices received or approved, unpaid.
overdue_supplier_invoices: Unpaid supplier invoices past due.
active_cpd_requirements: CPD requirements currently active.
cpd_activities_pending_verification: CPD activities awaiting verification.
open_cpd_goals: Development goals still open.
overdue_cpd_goals: Development goals past due.
live_assets: Assets not disposed.
assigned_assets: Assets assigned to a custodian.
lost_assets: Assets recorded lost.
assets_service_overdue: Assets past their service date.
open_asset_audits: Stocktakes still open.
unchecked_asset_audit_items: Stocktake items not yet checked.
open_data_requests: Data-protection requests still open.
overdue_data_requests: Data-protection requests past deadline.
open_data_breaches: Data breaches not yet closed.
breaches_regulator_overdue: Breaches past regulator notification deadline.
overdue_breach_actions: Breach actions past due.
active_insurance_policies: Insurance policies active and in date.
insurance_renewals_due: Insurance policies inside their renewal window.
expired_active_insurance_policies: Policies expired but still marked active.
open_insurance_claims: Insurance claims not yet settled or closed.
active_appeals: Fundraising appeals currently active.
pending_donations: Donations recorded but not yet received.
unthanked_donations: Received donations from known donors not yet thanked (count only).
overdue_pledges: Pledge instalments past their due date.
timesheets_awaiting_decision: Submitted timesheets awaiting approval.
disbursements_awaiting_decision: Matter disbursements awaiting a decision.
recovery_overdue_disbursements: Paid disbursements past their recovery date.
expense_claims_awaiting_decision: Client expense claims awaiting a decision.
active_it_systems: IT systems currently in use.
it_licence_renewals_overdue: System licences past their renewal date.
active_access_grants: Live system access grants.
admin_access_grants: Live admin-level access grants.
inactive_staff_access_grants: Live grants held by inactive staff.
open_access_reviews: Access reviews still open.
overdue_access_reviews: Access reviews past their due date.
published_rota_periods: Duty rota periods currently published.
pending_rota_swaps: Rota swap requests awaiting a decision.
open_onboarding_cases: Onboarding cases still in progress.
overdue_onboarding_tasks: Onboarding tasks past their due date.
probation_overdue_cases: Open onboarding cases past probation end.
open_safety_incidents: Workplace safety incidents not yet closed (count only).
overdue_safety_actions: Safety corrective actions past due.
active_backup_jobs: Backup jobs currently active.
backup_jobs_never_succeeded: Active backup jobs that have never had a successful run.
failed_backup_runs_7d: Failed backup runs in the last seven days.
restore_tests_due: Backup jobs due a passed restore test.
systems_without_backup: Active IT systems with no active backup job.
upcoming_room_bookings: Room bookings still ahead.
non_confidential_client_meetings: Client meetings booked into non-confidential rooms.
unfinished_appraisals: Appraisals in open cycles not yet completed.
overdue_appraisal_cycles: Open appraisal cycles past their due date.
travel_claims_awaiting_decision: Travel claims submitted and awaiting a decision.
travel_claims_awaiting_payment: Approved travel claims awaiting payment.
lost_site_keys: Site keys recorded lost.
overdue_key_returns: Issued site keys past their due-back date.
active_petty_floats: Petty cash floats currently active.
petty_balance_cents: Total petty cash balance in cents.
petty_unresolved_variances: Petty reconciliations with unresolved variance.
petty_never_reconciled: Active floats never reconciled.
supply_items_below_reorder: Supply items at or below reorder level.
supply_unresolved_variances: Supply counts with unresolved variance.
open_training_courses: External training courses open for booking.
training_waitlisted: Staff waitlisted for training courses.
training_past_unresolved: Past courses with unresolved bookings.
originals_held: Clients' original documents currently held.
originals_overdue_return: Originals past their due-return date.
originals_lost: Original documents recorded lost.
transport_outstanding_vouchers: Client transport vouchers issued, not resolved.
transport_outstanding_value_cents: Face value of outstanding vouchers in cents.
transport_past_expiry_vouchers: Issued vouchers past expiry, not yet swept.
transport_low_stock_batches: Active voucher batches with two or fewer remaining.
lone_work_active_sessions: Lone-working sessions currently active.
lone_work_overdue_sessions: Lone-working sessions past expected return.
lone_work_overdue_unescalated: Overdue lone-working sessions not yet escalated.
agency_bookings_unconfirmed_soon: Agency bookings starting within 48h, unconfirmed.
agency_bookings_past_unresolved: Agency bookings ended without an outcome.
agency_committed_cost_cents: Estimated cost of live agency bookings in cents.
waste_full_bins: Confidential-waste bins at 100% full.
waste_bins_needing_collection: Bins at 100% full with no collection booked.
waste_overdue_collections: Confidential-waste collections past their scheduled date.
translation_open_jobs: Written translation jobs requested or in progress.
translation_overdue_jobs: Open translation jobs past their due date.
translation_awaiting_check: Delivered translation jobs awaiting their check.
archive_boxes_stored: Archive boxes held in store.
archive_boxes_retrieved: Archive boxes currently out on retrieval.
archive_destruction_eligible: Stored boxes past retention review, no hold.
archive_overdue_returns: Retrieved boxes past their due-back date.
vehicles_bookable: Pool vehicles currently bookable.
vehicles_open_critical_defects: Open critical vehicle defects.
vehicle_live_bookings: Vehicle bookings not yet completed or cancelled.
adjustments_awaiting_decision: Adjustment requests awaiting a decision.
adjustments_review_overdue: Agreed adjustments past their review date.
visitors_on_site: Visitors currently signed in on site.
visitors_overstayed: Visitors on site past their expected departure.
mail_prepared_dispatches: Mail dispatches prepared, not yet sent.
mail_delivery_overdue: Sent dispatches past expected delivery.
franking_balance_cents: Franking credit balance in cents.
first_aid_ready: First-aid items in service and ready.
first_aid_out_of_service: First-aid items out of service.
first_aid_restock_required: First-aid items used, awaiting restock.
first_aid_check_overdue: First-aid items past their check interval.
utility_active_meters: Active utility meters.
utility_overdue_bills: Unpaid utility bills past their due date.
utility_disputed_bills: Utility bills under dispute.
fire_out_of_service: Fire equipment out of service.
fire_check_overdue: Fire equipment past its check interval.
fire_service_overdue: Fire equipment past its service due date.
fire_open_drills: Fire drills with open follow-up.
cleaning_overdue_visits: Scheduled cleaning visits past their day with no outcome.
cleaning_open_issues: Open cleaning issues.
helpdesk_open_tickets: Open helpdesk tickets.
helpdesk_overdue_tickets: Helpdesk tickets past their due date.
helpdesk_unassigned_tickets: Open helpdesk tickets with no assignee.
ppe_below_reorder: PPE items at or below reorder level.
ppe_expired_items: Active PPE items past expiry.
ppe_outstanding_units: PPE units issued and not yet returned.
pat_out_of_service: PAT appliances out of service.
pat_overdue: PAT appliances past their test interval.
pat_never_tested: PAT appliances never tested.
reminders_overdue: Scheduled reminders past their day.
reminders_unconfirmed: Sent reminders awaiting client confirmation.
reminders_failed: Reminders that failed after attempts.
parking_live_permits: Parking permits live today.
parking_expiring_permits: Parking permits expiring within 14 days.
parking_free_bays: Active parking bays with no live permit.
library_outstanding_loans: Library loans not yet returned.
library_overdue_loans: Library loans past their due date.
library_available_copies: Library copies available to loan.
water_out_of_service: Water outlets out of service.
water_flush_overdue: Water outlets past their flush interval.
water_never_flushed: Water outlets never flushed.
emergency_lights_out_of_service: Emergency lights out of service.
emergency_lights_never_tested: Emergency lights never tested.
dse_open_actions: Open DSE actions.
dse_overdue_actions: DSE actions past their due date.
dse_review_overdue: Staff whose latest DSE review is overdue.
dse_never_assessed: Active staff with no DSE assessment.
access_quarantined: Access equipment quarantined.
access_inspection_overdue: Access equipment past its inspection interval.
asbestos_action_required: Asbestos materials requiring action.
asbestos_damaged: Damaged asbestos materials not yet removed.
asbestos_inspection_overdue: Asbestos materials past their inspection interval.
chemicals_quarantined: Chemicals quarantined for missing controls.
chemicals_expired: Chemicals past their expiry date.
chemicals_assessment_overdue: Chemicals past their assessment interval.
lost_property_stored: Lost property items in store.
lost_property_retention_passed: Lost property past its retention deadline.
gift_aid_awaiting_payment: Gift Aid claims awaiting payment.
gift_aid_unclaimed_donations: Declared donations not yet claimed.
gift_aid_outstanding_cents: Gift Aid reclaim outstanding in cents.
pest_in_treatment: Pest contracts in treatment.
pest_visit_overdue: Pest contracts with overdue visits.
salt_below_minimum: Salt stores below minimum stock.
salt_total_stock_kg: Total gritting salt stock in kg.
air_poor_latest: Air monitors whose latest band is poor.
air_calibration_overdue: Air monitors overdue calibration.
continuity_open_actions: Open continuity follow-up actions.
continuity_overdue_actions: Overdue continuity follow-up actions.
lifts_isolated: Lifts isolated after a failed service.
lift_service_overdue: Lifts with overdue services.
boilers_isolated: Boilers isolated after an unsafe check.
boiler_service_overdue: Boilers with overdue services.
fridges_quarantined: Kitchen fridges quarantined after warm logs.
fridge_warm_latest: Fridges whose latest log is warm.
defibrillators_not_ready: Defibrillators not ready.
defibrillator_check_overdue: Defibrillators with overdue checks.
generators_not_ready: Generators not ready after their latest test.
generator_test_overdue: Generators with overdue load tests.
ev_chargers_out_of_service: EV chargers out of service.
ev_charger_inspection_overdue: EV chargers with overdue inspections.
cctv_cameras_fault: CCTV cameras at fault.
cctv_retention_short: CCTV cameras with retention below target.
solar_arrays_fault: Solar arrays at fault.
solar_reading_stale: Solar arrays with no recent reading.
ups_units_not_ready: UPS units not ready after their latest test.
ups_test_overdue: UPS units with overdue discharge tests.
intruder_alarms_out_of_service: Intruder alarms out of service.
intruder_alarm_service_overdue: Intruder alarms with overdue service.
aircon_units_out_of_service: Aircon units out of service.
aircon_poor_cooling: Aircon units cooling below the drop floor.
automatic_doors_out_of_service: Automatic doors out of service.
automatic_door_check_overdue: Automatic doors with overdue safety checks.
lightning_systems_out_of_service: Lightning systems out of service.
lightning_inspection_overdue: Lightning systems with overdue inspections.
air_compressors_out_of_service: Air compressors out of service.
compressor_examination_overdue: Air compressors with overdue examinations.
fuel_tanks_out_of_service: Fuel tanks out of service.
fuel_tank_bund_inadequate: Fuel tanks with bunds below 110 percent of capacity.
emergency_showers_out_of_service: Emergency showers out of service.
emergency_shower_check_overdue: Emergency showers with overdue activation checks.
gas_detectors_out_of_service: Gas detectors out of service.
gas_detector_calibration_overdue: Gas detectors with overdue calibrations.
fire_dampers_out_of_service: Fire dampers out of service.
fire_damper_test_overdue: Fire dampers with overdue drop tests.
smoke_vents_out_of_service: Smoke vents out of service.
smoke_vent_test_overdue: Smoke vents with overdue opening tests.
sewage_pumps_out_of_service: Sewage pumping stations out of service.
sewage_pump_check_overdue: Sewage pumping stations with overdue checks.
fume_cupboards_out_of_service: Fume cupboards out of service.
fume_cupboard_test_overdue: Fume cupboards with overdue containment tests.
autoclaves_out_of_service: Autoclaves out of service.
autoclave_test_overdue: Autoclaves with overdue sterilising tests.
hoists_out_of_service: Hoists out of service.
hoist_test_overdue: Hoists with overdue load tests.
dock_levellers_out_of_service: Dock levellers out of service.
dock_leveller_check_overdue: Dock levellers with overdue checks.
forklifts_out_of_service: Forklifts out of service.
forklift_test_overdue: Forklifts with overdue thorough examinations.
pallet_racking_out_of_service: Pallet racking bays out of service.
bay_check_overdue: Pallet racking bays with overdue checks.
access_platforms_out_of_service: Access platforms out of service.
platform_test_overdue: Access platforms with overdue tests.
dust_extractors_out_of_service: Dust extractors out of service.
extractor_test_overdue: Dust extractors with overdue tests.
overhead_cranes_out_of_service: Overhead cranes out of service.
crane_test_overdue: Overhead cranes with overdue tests.
conveyor_belts_out_of_service: Conveyor belts out of service.
conveyor_test_overdue: Conveyor belts with overdue tests.
roller_shutters_out_of_service: Roller shutters out of service.
shutter_test_overdue: Roller shutters with overdue tests.
waste_compactors_out_of_service: Waste compactors out of service.
compactor_test_overdue: Waste compactors with overdue tests.
escalators_out_of_service: Escalators out of service.
escalator_test_overdue: Escalators with overdue tests.
pressure_vessels_out_of_service: Pressure vessels out of service.
vessel_test_overdue: Pressure vessels with overdue tests.
cold_rooms_out_of_service: Cold rooms out of service.
cold_room_test_overdue: Cold rooms with overdue tests.
vehicle_lifts_out_of_service: Vehicle lifts out of service.
vehicle_lift_test_overdue: Vehicle lifts with overdue tests.
fire_sprinklers_out_of_service: Fire sprinklers out of service.
sprinkler_test_overdue: Fire sprinklers with overdue tests.
pool_plants_out_of_service: Pool plants out of service.
pool_plant_test_overdue: Pool plants with overdue tests.
scaffold_towers_out_of_service: Scaffold towers out of service.
scaffold_tower_test_overdue: Scaffold towers with overdue tests.
welding_sets_out_of_service: Welding sets out of service.
welding_set_test_overdue: Welding sets with overdue tests.
fire_extinguishers_out_of_service: Fire extinguishers out of service.
extinguisher_test_overdue: Fire extinguishers with overdue tests.
water_heaters_out_of_service: Water heaters out of service.
water_heater_test_overdue: Water heaters with overdue tests.
tail_lifts_out_of_service: Tail lifts out of service.
tail_lift_test_overdue: Tail lifts with overdue tests.
extraction_hoods_out_of_service: Extraction hoods out of service.
extraction_hood_test_overdue: Extraction hoods with overdue tests.
"""
)
