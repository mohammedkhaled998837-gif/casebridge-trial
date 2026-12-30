"""Round-28 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS; edit facts here, nowhere else. This round
predates the plain test shape: UPS readiness is counted by its own
status, the alarm register declares its signalling after its zone count,
and aircon poor-cooling is a counted status of its own. The domain
lifecycle bodies derive from these specs plus domain hooks in
equipment_engine."""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
ups plural=ups count_tests add_or table_override=ups_units status_default=ready
    attention_isolated=not_ready count_status=not_ready sound_status=ready
    unsound_status=not_ready interval_range=7..730
  fields capacity_va=3000[100..500000] runtime_target_min=30[1..1440]
    battery_health_floor_pct=70[0..100]
  add_raw_fields battery_health_floor_pct
  metrics battery_health_pct=100[0..100] runtime_min=30[0..1440] load_pct=50[0..100]
  statuses ready not_ready decommissioned
  label ups unit
  lifecycle_label ups unit
  help register a UPS unit
  help record a UPS discharge test outcome
  help decommission a UPS unit
  help list UPS units with derived readiness
  help list discharge tests for one UPS unit
  help not-ready and test-overdue UPS units
  bucket not_ready high is not ready after its latest test
  bucket test_overdue medium discharge test is overdue
  bucket battery_weak low battery health is below the floor
intruder-alarm id_arg=alarm_id add_or interval_field=service_interval_days
    last_field=last_service_on event_table_override=intruder_alarm_tests
    count_prefix=intruder_alarm audit_override=intruder_alarm
    count_overdue_key=intruder_alarm_service_overdue last_noun=service due_noun=service
    never_key=never_serviced interval_range=7..730
  fields zones=8[1..512]
  metrics zones_tested=8[0..512] zones_failed=0[0..512]
  text signalling=dual_path:dual_path,single_path,audible_only
  flag_specs battery_failed>battery_ok signalling_failed>signalling_ok
  functions add_alarm decommission_alarm list_alarms alarm_report
  list_filters signalling
  register_order fields text status interval last
  add_order premises location fields text interval last
  insert_order fields text interval last
  help register an intruder alarm panel
  help record a panel test outcome
  help decommission an intruder alarm panel
  help list intruder alarms with derived state
  help list tests for one panel
  help out-of-service and service-overdue panels
  bucket out_of_service high is out of service
  bucket service_overdue medium service is overdue
  bucket zones_untested low latest test left zones untested
aircon plural=aircon id_arg=unit_id count_tests add_or verb=service noun=service
    table_override=aircon_units event_table_override=aircon_services count_prefix=aircon
    !count_overdue audit_override=aircon detail_name_override=aircon_detail
    advisory_after_buckets interval_range=7..730
  fields cooling_kw_x10=70[10..10000] cooling_drop_floor_c_x10=50[0..700]
  required_fields cooling_drop_floor_c_x10
  metrics supply_temp_c_x10=120[-100..600] return_temp_c_x10=240[-100..600]
  flag_specs filter_not_cleaned>filter_cleaned condensate_blocked>condensate_clear
  statuses in_use poor_cooling out_of_service decommissioned
  attention_no_skip poor_cooling
  event_order outcome flags metrics
  event_arg_order by outcome on flags metrics
  label aircon unit
  lifecycle_label aircon unit
  attention_skip_statuses service_overdue:poor_cooling
  help register an air conditioning unit
  help record a judged aircon service
  help decommission an aircon unit
  help list aircon units with latest cooling verdict
  help list services for one unit
  help poor-cooling, out-of-service and overdue units
  bucket out_of_service high is out of service
  bucket poor_cooling medium cooling drop is below the floor ({latest_cooling_drop_c_x10} tenths
    of a degree)
  bucket service_overdue low service is overdue
  count_extra aircon_poor_cooling SELECT COUNT(*) FROM aircon_units WHERE status =
    'poor_cooling'
auto-door id_arg=door_id add_or verb=check noun=check table_override=automatic_doors
    event_table_override=automatic_door_checks count_prefix=automatic_door
    audit_override=automatic_door interval_range=7..730
  fields closing_force_ceiling_n=150[0..2000]
  required_fields closing_force_ceiling_n
  metrics closing_force_n=100[0..2000]
  text door_type=sliding:sliding,swing,revolving
  flag_specs sensor_failed>sensor_ok safety_edge_failed>safety_edge_ok
  functions add_door decommission_door list_doors door_report
  list_filters door_type
  event_order outcome flags metrics
  event_arg_order by outcome on flags metrics
  label automatic door
  lifecycle_label automatic door
  help register an automatic door
  help record a door safety check outcome
  help decommission an automatic door
  help list automatic doors with derived state
  help list checks for one door
  help out-of-service and check-overdue doors
  bucket out_of_service high is out of service
  bucket check_overdue medium safety check is overdue
"""
)
