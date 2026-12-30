"""Schema migration v26: pest control, gritting, air quality, continuity.

Operations only. Pest contracts derive visit due dates and activity
state from recorded visits. Salt stores never go negative or over
capacity; gritting runs draw stock down in the same transaction.
Air monitors judge CO2 readings against stated bands. Continuity
exercises spawn owned, dated actions that stay open until done.
Contractor, location, room, treatment and findings detail never
export as CSV registers.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V26: tuple[Table, ...] = parse_tables(
    """
pest_contracts private=contractor_detail,note csv_timestamps
  code!u pest=rodents premises_id>@premises? contractor_detail= status=active
    visit_interval_days#42 last_visit_on activity=none note=
  index idx_pest_contracts(id)
pest_visits private=treatment_detail,note csv_timestamps
  contract_id>@pest_contracts visited_by_staff_id>@staff visited_on! activity_found=none
    treatment_detail= recommendations_done#1 note=
  index idx_pest_visits(id)
salt_stores private=location_detail,note csv_timestamps
  code!u premises_id>@premises? location_detail= capacity_kg#500 stock_kg#0 minimum_kg#100
    status=in_use note=
  index idx_salt_stores(id)
gritting_runs private=areas_detail,note csv_timestamps
  store_id>@salt_stores run_by_staff_id>@staff run_on! forecast_min_c_x10#0 salt_used_kg#0
    areas_detail= incident_reported#0 note=
  index idx_gritting_runs(id)
air_monitors private=room_detail,note csv_timestamps
  code!u premises_id>@premises? room_detail= status=in_use calibration_interval_days#365
    last_calibrated_on note=
  index idx_air_monitors(id)
air_readings private=ventilation_action,note csv_timestamps
  monitor_id>@air_monitors recorded_by_staff_id>@staff recorded_on! co2_ppm#600 occupancy#0
    ventilation_action= note=
  index idx_air_readings(id)
continuity_exercises private=findings_detail,note csv_timestamps
  reference!u scenario=power_loss exercised_on! led_by_staff_id>@staff participants#1
    recovery_minutes#? outcome=completed findings_detail= note=
  index idx_continuity_exercises(id)
continuity_actions private=action_detail,note csv_timestamps
  exercise_id>@continuity_exercises owner_staff_id>@staff action_detail= due_on! status=open
    completed_on note=
  index idx_continuity_actions(id)
"""
)
