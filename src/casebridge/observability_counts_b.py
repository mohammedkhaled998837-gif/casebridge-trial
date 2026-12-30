"""Declared health counts for rounds 16-20, in report order."""

from .observability_common import count_rows

COUNTS_16_20: dict[int, tuple[str, ...]] = {
    16: count_rows(
        """
        active_rooms: rooms WHERE @active
        upcoming_room_bookings: room_bookings WHERE @booked AND substr(starts_at, 1, 10) >= @today
        room_no_shows_30d: room_bookings WHERE @no_show AND substr(starts_at, 1, 10) >=
          date('now', '-30 days')
        non_confidential_client_meetings: room_bookings b JOIN rooms r ON r.id = b.room_id WHERE
          b.kind = 'client_meeting' AND b.@booked AND r.confidential = 0 AND substr(b.starts_at, 1,
          10) >= @today
        open_appraisal_cycles: appraisal_cycles WHERE @open
        unfinished_appraisals: appraisals a JOIN appraisal_cycles c ON c.id = a.cycle_id WHERE
          c.@open AND a.status NOT IN ('completed', 'cancelled')
        overdue_appraisal_cycles: appraisal_cycles c WHERE c.@open AND c.due_on < @today AND
          EXISTS (SELECT 1 FROM appraisals a WHERE a.cycle_id = c.id AND a.status NOT IN
          ('completed', 'cancelled'))
        travel_claims_awaiting_decision: travel_claims WHERE @submitted
        travel_claims_awaiting_payment: travel_claims WHERE @approved
        issued_site_keys: site_keys WHERE @issued
        lost_site_keys: site_keys WHERE @lost
        overdue_key_returns: key_issues WHERE @issued AND due_back_on IS NOT NULL AND due_back_on
          < @today
        keys_held_by_inactive_staff: key_issues i JOIN staff s ON s.id = i.staff_id WHERE
          i.@issued AND s.active = 0
        """
    ),
    17: count_rows(
        """
        active_petty_floats: petty_floats WHERE @active
        petty_balance_cents: SELECT COALESCE(SUM(CASE kind WHEN 'spend' THEN -amount_cents ELSE
          amount_cents END), 0) FROM petty_transactions WHERE @recorded
        petty_unresolved_variances: petty_reconciliations WHERE @variance
        petty_never_reconciled: petty_floats f WHERE f.@active AND NOT EXISTS (SELECT 1 FROM
          petty_reconciliations r WHERE r.float_id = f.id)
        supply_items_below_reorder: supply_items i WHERE i.@active AND (SELECT COALESCE(SUM(CASE
          m.kind WHEN 'receipt' THEN m.quantity WHEN 'adjustment' THEN m.quantity ELSE -m.quantity
          END), 0) FROM supply_movements m WHERE m.item_id = i.id) <= i.reorder_level
        supply_unresolved_variances: supply_counts WHERE @variance
        open_training_courses: training_courses WHERE @open
        training_waitlisted: course_bookings WHERE @waitlisted
        training_past_unresolved: training_courses c WHERE c.@open AND c.ends_on < @today AND
          EXISTS (SELECT 1 FROM course_bookings b WHERE b.course_id = c.id AND b.@booked+waitlisted)
        originals_held: original_documents WHERE @held
        originals_overdue_return: original_documents WHERE @held AND due_return_on IS NOT NULL AND
          due_return_on < @today
        originals_lost: original_documents WHERE @lost
        """
    ),
    18: count_rows(
        """
        transport_outstanding_vouchers: transport_vouchers WHERE @issued
        transport_outstanding_value_cents: SELECT COALESCE(SUM(b.face_value_cents), 0) FROM
          transport_vouchers v JOIN transport_batches b ON b.id = v.batch_id WHERE v.@issued
        transport_past_expiry_vouchers: transport_vouchers WHERE @issued AND expires_on IS NOT
          NULL AND expires_on < @today
        transport_low_stock_batches: transport_batches b WHERE b.@active AND (b.expires_on IS NULL
          OR b.expires_on >= @today) AND b.quantity - (SELECT COUNT(*) FROM transport_vouchers v
          WHERE v.batch_id = b.id) <= 2
        lone_work_active_sessions: lone_work_sessions WHERE @active
        lone_work_overdue_sessions: lone_work_sessions WHERE @planned+active AND
          julianday(expected_back_at) < julianday('now')
        lone_work_overdue_unescalated: lone_work_sessions WHERE @planned+active AND escalated_at
          IS NULL AND julianday(expected_back_at) < julianday('now')
        agency_bookings_unconfirmed_soon: agency_interpreter_bookings WHERE @requested AND
          julianday(starts_at) BETWEEN julianday('now') AND julianday('now', '+2 days')
        agency_bookings_past_unresolved: agency_interpreter_bookings WHERE @requested+confirmed
          AND julianday(ends_at) < julianday('now')
        agency_committed_cost_cents: SELECT COALESCE(SUM(cost_cents), 0) FROM
          agency_interpreter_bookings WHERE @requested+confirmed
        waste_full_bins: waste_bins WHERE @active AND fill_percent >= 100
        waste_bins_needing_collection: waste_bins b WHERE b.@active AND b.fill_percent >= 100 AND
          NOT EXISTS (SELECT 1 FROM waste_collections c WHERE c.bin_id = b.id AND c.@scheduled)
        waste_overdue_collections: waste_collections WHERE @scheduled AND scheduled_on < @today
        """
    ),
    19: count_rows(
        """
        translation_open_jobs: translation_jobs WHERE @requested+in_progress
        translation_overdue_jobs: translation_jobs WHERE @requested+in_progress AND due_on <
          @today
        translation_awaiting_check: translation_jobs WHERE @delivered
        archive_boxes_stored: archive_boxes WHERE @stored
        archive_boxes_retrieved: archive_boxes WHERE @retrieved
        archive_destruction_eligible: archive_boxes WHERE @stored AND legal_hold = 0 AND
          retention_review_on <= @today
        archive_overdue_returns: archive_retrievals WHERE @received AND due_back_on < @today
        vehicles_bookable: pool_vehicles v WHERE v.@active AND (v.inspection_due_on IS NULL OR
          v.inspection_due_on >= @today) AND (v.insurance_due_on IS NULL OR v.insurance_due_on >=
          @today) AND NOT EXISTS (SELECT 1 FROM vehicle_defects d WHERE d.vehicle_id = v.id AND
          d.@open AND d.severity = 'critical')
        vehicles_open_critical_defects: vehicle_defects WHERE @open AND severity = 'critical'
        vehicle_live_bookings: vehicle_bookings WHERE @booked
        adjustments_awaiting_decision: access_adjustments WHERE @requested
        adjustments_review_overdue: access_adjustments WHERE @agreed AND review_on IS NOT NULL AND
          review_on < @today
        """
    ),
    20: count_rows(
        """
        visitors_on_site: visitor_visits WHERE @on_site
        visitors_overstayed: visitor_visits WHERE @on_site AND expected_out_at IS NOT NULL AND
          expected_out_at < datetime('now')
        mail_prepared_dispatches: mail_dispatches WHERE @prepared
        mail_delivery_overdue: mail_dispatches WHERE @sent AND expected_delivery_on IS NOT NULL
          AND expected_delivery_on < @today
        first_aid_out_of_service: first_aid_equipment WHERE @out_of_service
        first_aid_restock_required: first_aid_equipment WHERE restock_required = 1 AND @!retired
        first_aid_check_overdue: first_aid_equipment WHERE @!retired AND (last_checked_on IS NULL
          OR date(last_checked_on, '+' || check_interval_days || ' days') < @today)
        utility_overdue_bills: utility_bills WHERE @unpaid AND due_on IS NOT NULL AND due_on <
          @today
        utility_disputed_bills: utility_bills WHERE @disputed
        utility_active_meters: utility_meters WHERE @active
        franking_balance_cents: SELECT COALESCE((SELECT SUM(amount_cents) FROM franking_credits),
          0) - COALESCE((SELECT SUM(postage_cents) FROM mail_dispatches WHERE service = 'franked'
          AND @sent+delivered+returned+lost), 0)
        first_aid_ready: first_aid_equipment WHERE @in_service AND restock_required = 0 AND
          (pads_expiry_on IS NULL OR pads_expiry_on >= @today) AND (battery_expiry_on IS NULL OR
          battery_expiry_on >= @today)
        """
    ),
}
