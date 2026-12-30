"""Schema migration v24: water safety, emergency lighting, DSE, access.

Operations only. Water outlets record flushing and temperature checks
so a little-used outlet or an out-of-band temperature is visible, never
assumed safe. Emergency lights record functional and duration tests.
Display-screen-equipment assessments record workstation checks and the
actions they raise; health detail never exports. Access equipment
(ladders, towers, steps) records inspections so defective equipment is
quarantined, not used. Location detail never exports.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V24: tuple[Table, ...] = parse_tables(
    """
water_outlets private=location_detail,note
  code!u kind=tap premises_id>@premises? location_detail= status=in_service flush_interval_days#7
    last_flushed_on note=
  index idx_water_outlets(status, kind)
water_checks private=action_detail,note
  outlet_id>@water_outlets checked_by_staff_id>@staff checked_on! flushed_minutes#0
    temperature_tenths#? verdict=pass action_detail= note=
  index idx_water_checks(outlet_id, checked_on)
emergency_lights private=location_detail,note
  code!u kind=bulkhead premises_id>@premises? location_detail= status=in_service
    rated_duration_minutes#180 last_tested_on note=
  index idx_emergency_lights(status, kind)
emergency_light_tests private=fault_detail,note
  light_id>@emergency_lights tested_by_staff_id>@staff tested_on! test_kind=functional
    duration_minutes#0 outcome=pass fault_detail= remedied#0 note=
  index idx_emergency_light_tests(light_id, tested_on)
dse_assessments private=health_detail,note
  staff_id>@staff assessed_by_staff_id>@staff assessed_on! workstation_code= outcome=satisfactory
    review_due_on! health_detail= note=
  index idx_dse_assessments(staff_id, assessed_on)
dse_actions
  assessment_id>@dse_assessments title! owner_staff_id>@staff due_on! status=open completed_on
    note=
  index idx_dse_actions(status, due_on)
access_equipment private=location_detail,note
  code!u kind=ladder premises_id>@premises? location_detail= status=in_service
    inspection_interval_days#90 last_inspected_on note=
  index idx_access_equipment(status, kind)
access_inspections private=defect_detail,note
  equipment_id>@access_equipment inspected_by_staff_id>@staff inspected_on! outcome=pass
    defect_detail= remedied#0 note=
  index idx_access_inspections(equipment_id, inspected_on)
"""
)
