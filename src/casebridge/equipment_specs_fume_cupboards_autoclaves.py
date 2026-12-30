"""Round-31 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS; edit facts here, nowhere else. These
rounds predate the plain test shape, so verb/noun, hand-written help,
direct-finding flags and bespoke buckets/counts are declared per spec."""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
fume-cupboard id_arg=cupboard_id interval=365 count_tests add_or
    event_table_override=fume_cupboard_tests count_prefix=fume_cupboard
    audit_override=fume_cupboard
  fields sash_width_mm=1200[300..3000] min_face_velocity_cm_s=40[10..100]
  metrics face_velocity_cm_s=50[0..200]
  flag_specs sash_alarm_failed>sash_alarm_ok containment_failed>containment_ok
    flow_monitor_failed>flow_monitor_ok
  functions add_cupboard decommission_cupboard list_cupboards cupboard_report
  help register a fume cupboard
  help record a fume cupboard test outcome
  help decommission a fume cupboard
  help list fume cupboards with derived state
  help list tests for one fume cupboard
  help out-of-service and test-overdue fume cupboards
  bucket out_of_service high is out of service
  bucket test_overdue medium test is overdue
  bucket monitor_faulty low flow monitor failed its latest test
autoclave interval=91 count_tests add_or
  fields chamber_litres=100[1..2000] min_sterilising_temp_c=134[100..140]
    min_hold_minutes=3[1..60]
  metrics peak_temp_c=134[0..200] hold_minutes=3[0..240]
  flag_specs pressure_gauge_failed>pressure_gauge_ok door_seal_failed>door_seal_ok
    biological_indicator_failed>biological_indicator_ok
  help register a autoclave
  help record a autoclave test outcome
  help decommission a autoclave
  help list autoclaves with derived state
  help list tests for one autoclave
  help out-of-service and test-overdue autoclaves
  bucket out_of_service high is out of service
  bucket test_overdue medium test is overdue
  bucket pressure_faulty low pressure gauge failed its latest test
hoist add_or
  fields safe_working_load_kg=200[10..5000]
  metrics load_test_pct_swl=100[0..150]
  flag_specs brake_failed>brake_ok emergency_lower_failed>emergency_lower_ok
    battery_failed>battery_ok
  help register a hoist
  help record a hoist test outcome
  help decommission a hoist
  help list hoists with derived state
  help list tests for one hoist
  help out-of-service and test-overdue hoists
  bucket out_of_service high is out of service
  bucket test_overdue medium test is overdue
  bucket battery_faulty low battery failed its latest test
dock-leveller id_arg=leveller_id add_or verb=check noun=check
    event_table_override=dock_leveller_checks count_prefix=dock_leveller
    audit_override=dock_leveller
  fields capacity_kg=6000[100..50000] platform_width_mm=2000[500..4000] max_drift_mm=10[0..100]
  metrics drift_mm=0[0..500]
  flag_specs lip_failed>lip_ok hydraulic_failed>hydraulic_ok safety_leg_failed>safety_leg_ok
  functions add_leveller decommission_leveller list_levellers leveller_report
  help register a dock leveller
  help record a dock leveller check outcome
  help decommission a dock leveller
  help list dock levellers with derived state
  help list checks for one dock leveller
  help out-of-service and check-overdue dock levellers
  bucket out_of_service high is out of service
  bucket check_overdue medium check is overdue
  bucket safety_leg_faulty low safety leg failed its latest check
"""
)
