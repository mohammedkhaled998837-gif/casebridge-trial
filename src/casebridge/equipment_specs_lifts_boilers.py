"""Round-26 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS; edit facts here, nowhere else. This round
predates the plain test shape furthest: judged heating/fridge events with
required measurements, retire instead of decommission, defibrillator
expiry dates on the register and a self-test verdict. The two extra
commands (boiler service, defibrillator consumables) stay hand-written
in the round parser/handlers. The domain lifecycle bodies derive
from these specs plus domain hooks in equipment_engine."""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
lift count_tests add_or verb=service noun=service event_table_override=lift_services
    attention_isolated=isolated count_status=isolated unsound_status=isolated
    interval_range=30..730
  fields capacity_persons=8[1..50]
  flag_specs alarm_untested>alarm_tested
  statuses in_use isolated decommissioned
  help register a passenger lift
  help record a lift service outcome
  help decommission a lift
  help list lifts with derived service due dates
  help list services for one lift
  help isolated and service-overdue lifts
  bucket isolated high is isolated after a failed service
  bucket service_overdue medium service is overdue
boiler interval=365 count_tests add_or verb=check noun=check
    interval_field=service_interval_days last_field=last_service_on
    event_table_override=heating_checks count_prefix=boiler record_audit_override=heating_check
    detail_field=action_detail attention_area=heating attention_isolated=isolated
    count_status=isolated count_overdue_key=boiler_service_overdue unsound_status=isolated
    !record_updates_last !record_date_order due_noun=service never_by_count
    interval_range=30..730
  metrics flow_temp_c=70[0..120] pressure_bar_x10=15[0..60]
  text fuel=gas:gas,oil,electric,heat_pump
  flag_specs safety_valve_untested>safety_valve_tested
  functions add_boiler decommission_boiler list_boilers heating_report
  commands boiler-add heating-check boiler-decommission boiler-list heating-check-list
    report-heating
  statuses in_use isolated decommissioned
  list_filters fuel
  attention_no_skip caution
  event_order metrics flags
  event_arg_order by metrics on flags
  record_validation_order metrics on detail pre note
  required_metrics flow_temp_c pressure_bar_x10
  help register a heating boiler
  help record a judged heating check
  help decommission a boiler
  help list boilers with latest verdict
  help list checks for one boiler
  help isolated, caution and service-overdue boilers
  bucket isolated high isolated after an unsafe check
  bucket service_overdue medium service is overdue
  bucket caution low latest check is caution
fridge interval=0 verb=log noun=log interval_field=test_interval_days last_field=last_test_on
    by_field=recorded_by_staff_id on_field=recorded_on event_table_override=fridge_logs
    count_prefix=fridge !count_overdue detail_field=action_detail report_due_arg= !list_as_of
    attention_area=kitchen_fridges attention_isolated=quarantined count_status=quarantined
    terminal_status=retired unsound_status=quarantined !record_updates_last !record_date_order
    due_style=none !report_overdue !detail_as_of never_key=never_logged never_by_count
  fields target_max_c_x10=50[-300..150]
  metrics temp_c_x10=40[-400..400]
  text kind=fridge:fridge,freezer
  flag_specs stock_discarded
  functions add_fridge retire_fridge list_fridges fridge_report
  commands fridge-add fridge-log fridge-retire fridge-list fridge-log-list report-fridges
  statuses in_use quarantined retired
  list_filters kind
  attention_no_skip warm_latest
  event_order metrics flags
  event_arg_order by metrics on flags
  register_order text status fields
  add_order text premises location fields
  insert_order text fields
  record_validation_order metrics on detail note
  required_metrics temp_c_x10
  add_raw_fields target_max_c_x10
  label {kind}
  lifecycle_label fridge
  help register a kitchen fridge or freezer
  help record a judged temperature log
  help retire a fridge
  help list fridges with latest temperature
  help list temperature logs for one fridge
  help quarantined and warm-latest fridges
  bucket quarantined high quarantined after warm logs
  bucket warm_latest medium latest log warm ({latest_temp_c}C)
  count_extra fridge_warm_latest SELECT COUNT(*) FROM fridges f WHERE f.status = 'in_use' AND
    (SELECT temp_c_x10 FROM fridge_logs l WHERE l.fridge_id = f.id ORDER BY recorded_on DESC, id
    DESC LIMIT 1) > f.target_max_c_x10
defibrillator interval=0 verb=check noun=check interval_field=check_interval_days
    event_table_override=defibrillator_checks report_due_default=60 count_prefix=defibrillator
    status_default=ready outcome_field=self_test detail_field=findings_detail
    report_due_arg=expiry_within_days attention_isolated=not_ready count_status=not_ready
    count_overdue_key=defibrillator_check_overdue terminal_status=retired sound_status=ready
    unsound_status=not_ready add_status=not_ready
    never_by_count report_due_max=730
  flag_specs pads_missing>pads_present cabinet_blocked>cabinet_accessible
  functions add_defibrillator retire_defibrillator list_defibrillators defibrillator_report
  commands defibrillator-add defibrillator-check defibrillator-retire defibrillator-list
    defibrillator-check-list report-defibrillators
  statuses ready not_ready retired
  attention_no_skip check_overdue
  fields check_interval_days=30[1..730]
  required_fields check_interval_days
  register_order status dates fields last
  add_order premises location dates fields
  insert_order status dates fields
  date_fields pads_expire_on battery_expire_on
  outcome_choices pass fail
  count_overdue_sql SELECT COUNT(*) FROM defibrillators WHERE status != 'retired' AND
    (last_check_on IS NULL OR
     date(last_check_on, '+' || check_interval_days || ' days') < date('now'))
  attention_skip_unless_flags check_overdue>ready
  help register a defibrillator
  help record a readiness check
  help retire a defibrillator
  help list defibrillators with derived readiness
  help list checks for one defibrillator
  help not-ready and check-overdue defibrillators
  bucket not_ready high is not ready
  bucket check_overdue low check is overdue
"""
)
