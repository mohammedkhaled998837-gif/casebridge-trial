"""Round-32 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS; edit facts here, nowhere else. These
rounds predate the plain test shape, so verb/noun, hand-written help,
direct-finding flags and bespoke buckets/counts are declared per spec."""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
forklift count_tests add_or
  fields rated_capacity_kg=2500[100..20000] max_chain_wear_pct=3[1..10]
  metrics load_test_kg=2500[0..30000] chain_wear_pct=1[0..20]
  flag_specs brake_failed>brake_ok mast_failed>mast_ok beacon_failed>beacon_ok
  judgements load_short<rated_capacity_kg chain_worn>max_chain_wear_pct
  available available_capacity_kg
  flag_keys_override brake_failed mast_failed beacon_faulty
  sound brake, mast, beacon
  help register a forklift
  help record a forklift test outcome
  help decommission a forklift
  help list forklifts with derived state
  help list tests for one forklift
  help out-of-service and test-overdue forklifts
  bucket out_of_service high is out of service
  bucket test_overdue medium test is overdue
  bucket beacon_faulty low beacon failed its latest test
pallet-racking plural=pallet-racking id_arg=bay_id interval=365 count_tests add_or verb=check
    noun=check event_table_override=racking_checks record_audit_override=racking_check
  fields pallet_positions=24[1..1000] max_upright_lean_mm=15[1..100]
  metrics upright_lean_mm=0[0..500]
  flag_specs beam_clips_failed>beam_clips_ok upright_failed>upright_ok
    load_notice_failed>load_notice_ok
  judgements lean_excessive>max_upright_lean_mm
  available available_pallet_positions
  functions add_bay decommission_bay list_bays bay_report
  flag_keys_override clips_missing upright_damaged notice_missing
  label pallet racking bay
  sound beam clips, upright, load notice
  help register a pallet racking bay
  help record a pallet racking bay check outcome
  help decommission a pallet racking bay
  help list pallet racking with derived state
  help list checks for one pallet racking bay
  help out-of-service and check-overdue pallet racking
  bucket out_of_service high is out of service
  bucket check_overdue medium check is overdue
  bucket notice_missing low load notice failed its latest check
access-platform id_arg=platform_id add_or
  fields platform_capacity_kg=230[50..2000] max_height_cm=800[100..6000]
  metrics load_test_kg=230[0..5000]
  flag_specs tilt_alarm_failed>tilt_alarm_ok emergency_descent_failed>emergency_descent_ok
    battery_failed>battery_ok
  judgements load_short<platform_capacity_kg
  available available_capacity_kg
  functions add_platform decommission_platform list_platforms platform_report
  flag_keys_override tilt_alarm_failed descent_failed battery_faulty
  sound tilt alarm, emergency descent, battery
  help register a access platform
  help record a access platform test outcome
  help decommission a access platform
  help list access platforms with derived state
  help list tests for one access platform
  help out-of-service and test-overdue access platforms
  bucket out_of_service high is out of service
  bucket test_overdue medium test is overdue
  bucket battery_faulty low battery failed its latest test
dust-extractor id_arg=extractor_id interval=365 add_or
  fields hood_count=4[1..100] min_capture_velocity_cm_s=50[10..200]
  metrics capture_velocity_cm_s=60[0..300]
  flag_specs duct_failed>duct_ok filter_failed>filter_ok gauge_failed>gauge_ok
  judgements velocity_low<min_capture_velocity_cm_s
  available available_hoods
  functions add_extractor decommission_extractor list_extractors extractor_report
  flag_keys_override duct_failed filter_failed gauge_faulty
  sound duct, filter, gauge
  help register a dust extractor
  help record a dust extractor test outcome
  help decommission a dust extractor
  help list dust extractors with derived state
  help list tests for one dust extractor
  help out-of-service and test-overdue dust extractors
  bucket out_of_service high is out of service
  bucket test_overdue medium test is overdue
  bucket gauge_faulty low gauge failed its latest test
"""
)
