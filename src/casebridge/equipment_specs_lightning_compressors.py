"""Round-29 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS; edit facts here, nowhere else. These
rounds predate the plain test shape, so verb/noun, hand-written help,
direct-finding flags and bespoke buckets/counts are declared per spec."""

from .equipment_common import EquipmentSpec, parse_specs
from .settings import UNITED_KINGDOM as UK

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    f"""
lightning plural=lightning id_arg=system_id interval=365 count_tests add_or verb=inspect
    noun=inspection table_override=lightning_systems event_table_override=lightning_inspections
    count_prefix=lightning audit_override=lightning interval_range=7..1825
  fields down_conductors=4[1..200] earth_ceiling_ohms_x10=100[1..10000]
  metrics conductors_tested=4[0..200] conductors_failed=0[0..200]
    earth_resistance_ohms_x10=50[0..100000]
  flag_specs continuity_failed>continuity_ok surge_failed>surge_ok
  functions add_system decommission_system list_systems lightning_report
  label lightning system
  help register a lightning protection system
  help record a lightning inspection outcome
  help decommission a lightning system
  help list lightning systems with derived state
  help list inspections for one system
  help out-of-service and inspection-overdue systems
  bucket out_of_service high is out of service
  bucket inspection_overdue medium inspection is overdue
  bucket surge_unprotected low surge protection failed its latest test
compressor interval=365 add_or verb=examine noun=examination table_override=air_compressors
    event_table_override=compressor_examinations audit_override=compressor
    interval_range=7..1825
  fields receiver_litres=500[10..100000] max_pressure_bar_x10=100[10..1000]
  metrics working_pressure_bar_x10=80[0..2000]
  flag_specs relief_valve_failed>relief_valve_ok pressure_gauge_failed>pressure_gauge_ok
    drain_blocked>drain_ok
  label air compressor
  help register an air compressor
  help record a compressor examination outcome
  help decommission an air compressor
  help list air compressors with derived state
  help list examinations for one compressor
  help out-of-service and examination-overdue compressors
  bucket out_of_service high is out of service
  bucket examination_overdue medium examination is overdue
  bucket gauge_faulty low pressure gauge is faulty
fuel-tank id_arg=tank_id count_tests add_or verb=inspect noun=inspection
    event_table_override=fuel_tank_inspections count_prefix=fuel_tank !count_overdue
    audit_override=fuel_tank interval_range=7..1825
  fields capacity_litres=5000[100..1000000] bund_capacity_litres=5500[0..2000000]
    reserve_pct=20[0..90]
  metrics level_pct=80[0..100]
  text fuel_type=diesel:diesel,kerosene,petrol,heating_oil,lpg
  flag_specs leak_detected bund_contaminated gauge_failed>gauge_ok
  functions add_tank decommission_tank list_tanks fuel_tank_report
  list_filters fuel_type
  add_none_fields bund_capacity_litres reserve_pct
  help register a fuel tank
  help record a fuel tank inspection outcome
  help decommission a fuel tank
  help list fuel tanks with derived bund and level state
  help list inspections for one tank
  help out-of-service, low-fuel and bund-inadequate tanks
  bucket out_of_service high is out of service
  bucket bund_inadequate medium bund is below {UK.oil_bund_percent} percent of capacity
  bucket low_fuel medium level is at or below its reserve ({{latest_level_pct}} percent)
  bucket inspection_overdue low inspection is overdue
  count_extra fuel_tank_bund_inadequate SELECT COUNT(*) FROM fuel_tanks WHERE status !=
    'decommissioned' AND bund_capacity_litres * 100 < capacity_litres * {UK.oil_bund_percent}
emergency-shower id_arg=shower_id interval=7 add_or verb=check noun=check
    event_table_override=emergency_shower_checks report_due_default=7
    count_prefix=emergency_shower audit_override=emergency_shower interval_range=1..365
  fields shower_flow_floor_x10=750[10..5000] eyewash_flow_floor_x10=15[1..1000]
  metrics shower_flow_x10=800[0..10000] eyewash_flow_x10=20[0..2000]
    water_temp_c_x10=250[0..1000]
  flag_specs access_blocked>access_clear
  functions add_shower decommission_shower list_showers shower_report
  help register an emergency shower unit
  help record an activation check outcome
  help decommission an emergency shower
  help list emergency showers with derived state
  help list checks for one shower unit
  help out-of-service and check-overdue showers
  bucket out_of_service high is out of service
  bucket check_overdue medium activation check is overdue
  bucket temp_out_of_band low water temperature is outside the tepid band
"""
)
