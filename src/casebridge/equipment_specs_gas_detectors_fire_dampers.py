"""Round-30 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS; edit facts here, nowhere else. These
rounds predate the plain test shape, so verb/noun, hand-written help,
direct-finding flags and bespoke buckets/counts are declared per spec."""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
gas-detector id_arg=detector_id count_tests add_or verb=calibrate noun=calibration
    event_table_override=gas_detector_calibrations count_prefix=gas_detector
    audit_override=gas_detector interval_range=7..1825
  fields sensor_count=4[1..200] alarm_threshold_pct_lel=20[1..100]
  metrics sensors_tested=4[0..200] sensors_failed=0[0..200] zero_drift_pct=0[-100..100]
    span_error_pct=0[0..100]
  text gas_type=methane:methane,carbon_monoxide,hydrogen_sulphide,oxygen,refrigerant,other
  flag_specs alarm_failed>alarm_ok
  functions add_detector decommission_detector list_detectors gas_detector_report
  list_filters gas_type
  help register a fixed gas detector
  help record a gas detector calibration outcome
  help decommission a gas detector
  help list gas detectors with derived state
  help list calibrations for one detector
  help out-of-service and calibration-overdue detectors
  bucket out_of_service high is out of service
  bucket calibration_overdue medium calibration is overdue
  bucket drift_high low zero drift is beyond five percent ({latest_zero_drift_pct} percent)
fire-damper id_arg=damper_id interval=365 count_tests add_or
    event_table_override=fire_damper_tests count_prefix=fire_damper audit_override=fire_damper
    interval_range=7..1825
  fields duct_width_mm=600[50..5000] duct_height_mm=400[50..5000] fusible_link_c=72[40..200]
  metrics blades_closed_pct=100[0..100]
  flag_specs release_failed>release_ok reset_failed>reset_ok obstruction_found
  functions add_damper decommission_damper list_dampers damper_report
  help register a fire damper
  help record a fire damper drop test outcome
  help decommission a fire damper
  help list fire dampers with derived state
  help list tests for one damper
  help out-of-service and test-overdue dampers
  bucket out_of_service high is out of service
  bucket test_overdue medium drop test is overdue
  bucket reset_pending low was left unreset after its test
smoke-vent id_arg=vent_id interval=30 add_or event_table_override=smoke_vent_tests
    report_due_default=14 count_prefix=smoke_vent audit_override=smoke_vent
  fields vent_area_m2_x100=100[1..100000] min_opening_angle_deg=60[5..180]
  metrics opening_angle_deg=90[0..180]
  flag_specs battery_failed>battery_ok override_failed>manual_override_ok obstruction_found
  functions add_vent decommission_vent list_vents vent_report
  help register a smoke vent
  help record a smoke vent opening test outcome
  help decommission a smoke vent
  help list smoke vents with derived state
  help list tests for one vent
  help out-of-service and test-overdue vents
  bucket out_of_service high is out of service
  bucket test_overdue medium opening test is overdue
  bucket battery_faulty low battery backup failed its latest test
sewage-pump id_arg=station_id interval=30 add_or verb=check noun=check
    event_table_override=sewage_pump_checks report_due_default=14 count_prefix=sewage_pump
    audit_override=sewage_pump !decommissioned_cannot
  fields pump_count=2[1..20] chamber_capacity_litres=2000[100..1000000]
    high_level_pct=80[10..100]
  metrics pumps_running=2[0..20] pumps_failed=0[0..20] level_pct=40[0..100]
  flag_specs float_switch_failed>float_switch_ok alarm_failed>high_level_alarm_ok
  functions add_station decommission_station list_stations station_report
  attention_no_skip degraded
  label sewage pumping station
  help register a sewage pumping station
  help record a sewage pump check outcome
  help decommission a sewage pumping station
  help list sewage pumping stations with derived state
  help list checks for one station
  help out-of-service, degraded and high-level stations
  bucket out_of_service high is out of service
  bucket high_level medium level is at or above its high threshold ({latest_level_pct} percent)
  bucket degraded medium is running on standby ({latest_pumps_failed} pump failed)
  bucket check_overdue low check is overdue
"""
)
