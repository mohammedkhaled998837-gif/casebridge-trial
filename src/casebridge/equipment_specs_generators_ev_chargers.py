"""Round-27 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS; edit facts here, nowhere else. This round
predates the plain test shape: judged CCTV/solar events carry no outcome,
solar readings require their measurements and keep no test interval, and
readiness statuses are counted by their own names. The domain lifecycle
bodies derive from these specs plus domain hooks in equipment_engine."""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
generator interval=30 count_tests add_or report_due_default=14 status_default=ready
    attention_isolated=not_ready count_status=not_ready sound_status=ready
    unsound_status=not_ready interval_range=7..365
  fields capacity_kva=50[1..5000]
  metrics fuel_pct=80[0..100] load_pct=50[0..100]
  flag_specs start_failed>started_ok
  statuses ready not_ready decommissioned
  event_order outcome flags metrics
  event_arg_order by outcome on flags metrics
  help register a backup generator
  help record a generator load test outcome
  help decommission a generator
  help list generators with derived readiness
  help list load tests for one generator
  help not-ready and test-overdue generators
  bucket not_ready high is not ready after its latest test
  bucket test_overdue medium load test is overdue
  bucket fuel_low low fuel is below the reserve floor
ev-charger id_arg=charger_id add_or verb=inspect noun=inspection
    event_table_override=ev_charger_inspections count_prefix=ev_charger
    audit_override=ev_charger report_entries_key=chargers interval_range=30..730
  fields power_kw_x10=220[10..5000]
  text connector=type2:type2,ccs,chademo,three_pin
  flag_specs cable_damaged>cable_ok earth_untested>earth_tested
  functions add_charger decommission_charger list_chargers charger_report
  list_filters connector
  label ev charger
  help register an EV charge point
  help record a charger inspection outcome
  help decommission an EV charger
  help list EV chargers with derived availability
  help list inspections for one charger
  help out-of-service and inspection-overdue chargers
  bucket out_of_service high is out of service
  bucket inspection_overdue medium inspection is overdue
cctv-camera id_arg=camera_id interval=30 add_or verb=check noun=check
    event_table_override=cctv_checks report_due_default=14 count_prefix=cctv !count_overdue
    audit_override=cctv_camera record_audit_override=cctv_check detail_field=findings_detail
    attention_isolated=fault count_status=fault terminal_status=retired unsound_status=fault
    report_entries_key=cameras interval_range=7..365
  fields retention_target_days=31[1..365]
  metrics retention_days_observed=31[0..365]
  flag_specs not_recording>recording_ok image_unclear>image_clear
  functions add_camera retire_camera list_cameras camera_report
  commands cctv-camera-add cctv-check cctv-camera-retire cctv-camera-list cctv-check-list
    report-cctv
  statuses in_use fault retired
  attention_no_skip retention_short
  event_order flags metrics
  event_arg_order by on flags metrics
  register_order status fields interval last
  attention_skip_flags check_overdue>retention_short
  help register a CCTV camera
  help record a judged CCTV check
  help retire a CCTV camera
  help list CCTV cameras with latest verdict
  help list checks for one camera
  help fault, short-retention and check-overdue cameras
  bucket fault high is at fault
  bucket retention_short medium retention is below target ({latest_retention_days} of
    {retention_target_days} days)
  bucket check_overdue low check is overdue
  count_extra cctv_retention_short SELECT COUNT(*) FROM cctv_cameras c WHERE c.status = 'in_use'
    AND (SELECT retention_days_observed FROM cctv_checks k WHERE k.camera_id = c.id ORDER BY
    checked_on DESC, id DESC LIMIT 1) < c.retention_target_days
solar-array id_arg=array_id interval=0 count_tests add_or verb=reading noun=reading
    interval_field=test_interval_days by_field=recorded_by_staff_id on_field=recorded_on
    event_table_override=solar_readings count_prefix=solar audit_override=solar_array
    record_audit_override=solar_reading detail_field=findings_detail report_due_arg=
    attention_isolated=fault count_status=fault count_overdue_key=solar_reading_stale
    unsound_status=fault cannot_verb=read due_style=none report_entries_key=arrays
    report_overdue_key=reading_stale never_key=never_read
  fields capacity_kwp_x10=100[1..100000] panels=25[1..100000]
    fault_ratio_pct=50[0..100] underperforming_ratio_pct=80[0..100]
  add_raw_fields fault_ratio_pct underperforming_ratio_pct
  metrics generation_kwh_x10=0[0..10000000] expected_kwh_x10=0[1..10000000]!
  flag_specs inverter_fault>inverter_ok
  functions add_array decommission_array list_arrays array_report
  commands solar-array-add solar-reading solar-array-decommission solar-array-list
    solar-reading-list report-solar
  statuses in_use fault decommissioned
  attention_no_skip underperforming
  event_order metrics flags
  event_arg_order by metrics on flags
  register_order fields status last
  add_order premises location fields
  insert_order fields
  required_metrics generation_kwh_x10 expected_kwh_x10
  count_overdue_sql SELECT COUNT(*) FROM solar_arrays WHERE status != 'decommissioned' AND
    (last_reading_on IS NULL OR date(last_reading_on, '+35 days') < date('now'))
  help register a rooftop solar array
  help record a judged generation reading
  help decommission a solar array
  help list solar arrays with latest verdict
  help list readings for one array
  help fault, underperforming and stale-reading arrays
  bucket fault high is at fault
  bucket underperforming medium is underperforming ({latest_ratio_pct}% of expected)
  bucket reading_stale low has no recent reading
"""
)
