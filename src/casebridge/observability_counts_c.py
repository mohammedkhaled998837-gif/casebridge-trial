"""Declared health counts for rounds 21-25, in report order."""

from .observability_common import count_rows

_UNPAID = """(SELECT MAX(0, c.reclaim_total_cents - c.paid_cents - COALESCE((
    SELECT SUM(i.reclaim_cents) FROM gift_aid_claim_items i
    JOIN donations d ON d.id = i.donation_id
    WHERE i.claim_id = c.id AND d.status = 'refunded'
), 0)) AS outstanding FROM gift_aid_claims c
WHERE c.status IN ('submitted', 'part_paid'))""".replace("\n", " ")

COUNTS_21_25: dict[int, tuple[str, ...]] = {
    21: count_rows(
        """
        fire_out_of_service: fire_equipment WHERE @out_of_service
        fire_check_overdue: fire_equipment WHERE @!retired AND (last_checked_on IS NULL OR
          date(last_checked_on, '+' || check_interval_days || ' days') < @today)
        fire_service_overdue: fire_equipment WHERE @!retired AND service_due_on IS NOT NULL AND
          service_due_on < @today
        fire_open_drills: fire_drills WHERE @open
        cleaning_overdue_visits: cleaning_visits WHERE @scheduled AND scheduled_on < @today
        cleaning_open_issues: cleaning_issues WHERE @open
        helpdesk_open_tickets: helpdesk_tickets WHERE @open+in_progress+waiting
        helpdesk_overdue_tickets: helpdesk_tickets WHERE @open+in_progress+waiting AND due_on <
          @today
        helpdesk_unassigned_tickets: helpdesk_tickets WHERE @open+in_progress+waiting AND
          assignee_staff_id IS NULL
        ppe_below_reorder: ppe_items WHERE @active AND stock_quantity - COALESCE((SELECT
          SUM(quantity - returned_quantity) FROM ppe_issues WHERE item_id = ppe_items.id), 0) <=
          reorder_level
        ppe_expired_items: ppe_items WHERE @active AND expiry_on IS NOT NULL AND expiry_on <
          @today
        ppe_outstanding_units: SELECT COALESCE(SUM(quantity - returned_quantity), 0) FROM
          ppe_issues
        """
    ),
    22: count_rows(
        """
        pat_out_of_service: pat_appliances WHERE @out_of_service
        pat_overdue: pat_appliances WHERE @!retired AND (last_tested_on IS NULL OR
          date(last_tested_on, '+' || test_interval_days || ' days') < @today)
        pat_never_tested: pat_appliances WHERE @!retired AND last_tested_on IS NULL
        reminders_overdue: appointment_reminders WHERE @scheduled AND scheduled_on < @today
        reminders_unconfirmed: appointment_reminders WHERE @sent
        reminders_failed: appointment_reminders WHERE @failed
        parking_live_permits: parking_permits WHERE @active AND starts_on <= @today AND ends_on >=
          @today
        parking_expiring_permits: parking_permits WHERE @active AND ends_on >= @today AND ends_on
          <= date('now', '+14 days')
        parking_free_bays: parking_bays WHERE @active AND id NOT IN (SELECT bay_id FROM
          parking_permits WHERE @active AND starts_on <= @today AND ends_on >= @today)
        library_outstanding_loans: library_loans WHERE @outstanding
        library_overdue_loans: library_loans WHERE @outstanding AND due_on < @today
        library_available_copies: SELECT COALESCE(SUM(copies_total), 0) - (SELECT COUNT(*) FROM
          library_loans WHERE @outstanding) FROM library_items WHERE @active
        """
    ),
    23: count_rows(
        """
        water_out_of_service: water_outlets WHERE @out_of_service
        water_flush_overdue: water_outlets WHERE @!retired AND (last_flushed_on IS NULL OR
          date(last_flushed_on, '+' || flush_interval_days || ' days') < @today)
        water_never_flushed: water_outlets WHERE @!retired AND last_flushed_on IS NULL
        emergency_lights_out_of_service: emergency_lights WHERE @out_of_service
        emergency_lights_never_tested: emergency_lights WHERE @!retired AND last_tested_on IS NULL
        dse_open_actions: dse_actions WHERE @open
        dse_overdue_actions: dse_actions WHERE @open AND due_on < @today
        dse_review_overdue: dse_assessments a WHERE a.review_due_on < @today AND a.id = (SELECT id
          FROM dse_assessments WHERE staff_id = a.staff_id ORDER BY assessed_on DESC, id DESC LIMIT
          1)
        dse_never_assessed: staff WHERE active = 1 AND id NOT IN (SELECT staff_id FROM
          dse_assessments)
        access_quarantined: access_equipment WHERE @quarantined
        access_inspection_overdue: access_equipment WHERE @!retired AND (last_inspected_on IS NULL
          OR date(last_inspected_on, '+' || inspection_interval_days || ' days') < @today)
        """
    ),
    24: count_rows(
        f"""
        asbestos_action_required: asbestos_materials WHERE @action_required
        asbestos_damaged: asbestos_materials WHERE condition = 'damaged' AND @!removed
        asbestos_inspection_overdue: asbestos_materials WHERE @!removed AND (last_inspected_on IS
          NULL OR date(last_inspected_on, '+' || inspection_interval_days || ' days') < @today)
        chemicals_quarantined: chemicals WHERE @quarantined
        chemicals_expired: chemicals WHERE @!disposed AND expires_on IS NOT NULL AND expires_on <
          @today
        chemicals_assessment_overdue: chemicals WHERE @!disposed AND (last_assessed_on IS NULL OR
          date(last_assessed_on, '+' || assessment_interval_days || ' days') < @today)
        lost_property_stored: lost_property_items WHERE @stored
        lost_property_retention_passed: lost_property_items WHERE @stored AND date(found_on, '+'
          || retention_days || ' days') <= @today
        gift_aid_awaiting_payment: {_UNPAID} WHERE outstanding > 0
        gift_aid_unclaimed_donations: donations d WHERE d.gift_aid_declared = 1 AND d.@received
          AND d.id NOT IN (SELECT donation_id FROM gift_aid_claim_items)
        gift_aid_outstanding_cents: SELECT COALESCE(SUM(outstanding), 0) FROM {_UNPAID}
        """
    ),
    25: count_rows(
        """
        pest_in_treatment: pest_contracts WHERE @treatment
        pest_visit_overdue: pest_contracts WHERE @active+treatment AND (last_visit_on IS NULL OR
          date(last_visit_on, '+' || visit_interval_days || ' days') < @today)
        salt_below_minimum: salt_stores WHERE @in_use AND stock_kg < minimum_kg
        salt_total_stock_kg: SELECT COALESCE(SUM(stock_kg), 0) FROM salt_stores WHERE @in_use
        gritting_incidents: gritting_runs WHERE incident_reported = 1
        air_poor_latest: air_monitors m WHERE m.@in_use AND (SELECT co2_ppm FROM air_readings r
          WHERE r.monitor_id = m.id ORDER BY recorded_on DESC, id DESC LIMIT 1) > 1000
        air_calibration_overdue: air_monitors WHERE @in_use AND (last_calibrated_on IS NULL OR
          date(last_calibrated_on, '+' || calibration_interval_days || ' days') < @today)
        continuity_open_actions: continuity_actions WHERE @open
        continuity_overdue_actions: continuity_actions WHERE @open AND due_on < @today
        continuity_exercises: continuity_exercises
        """
    ),
}
