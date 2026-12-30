"""Round-36 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs
from .settings import UNITED_KINGDOM as UK

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    f"""
fire-extinguisher id=extinguisher_id interval=365 count_tests
  fields capacity_kg=6[1..100] min_pressure_tenths_bar=100[10..300] max_damaged_parts=0[0..50]
  metrics pressure_tenths_bar=140[0..400] damaged_parts=0[0..200]
  flags hose nozzle gauge
  judgements pressure_short<min_pressure_tenths_bar damage_excessive>max_damaged_parts
  available available_capacity_kg
  functions add_extinguisher decommission_extinguisher list_fire_extinguishers extinguisher_report
  schema test_interval_days=182
water-heater interval=365 count_tests
  fields capacity_litres=300[1..10000]
    min_stored_temp_c={UK.hot_water_stored_min_c}[0..100] max_outlet_temp_c=60[0..100]
  metrics stored_temp_c=65[0..200] outlet_temp_c=50[0..200]
  flags thermostat relief_valve gauge
  judgements stored_temp_low<min_stored_temp_c outlet_temp_excessive>max_outlet_temp_c
  available available_capacity_litres
  schema test_interval_days=30
  sound thermostat, relief_valve, gauge
tail-lift
  fields rated_capacity_kg=500[10..5000] max_damaged_parts=0[0..20]
  metrics load_test_kg=500[0..10000] damaged_parts=0[0..100]
  flags hydraulic safety_bar beacon
  judgements load_short<rated_capacity_kg damage_excessive>max_damaged_parts
  available available_capacity_kg
  schema max_damaged_parts=1 test_interval_days=30
  sound hydraulic, safety bar, tag
extraction-hood
  fields hood_width_mm=1800[100..10000] min_face_velocity_tenths=5[1..50]
    max_blocked_filter_pct=25[0..100]
  metrics face_velocity_tenths=7[0..50] blocked_filter_pct=5[0..100]
  flags fan damper light
  judgements face_velocity_low<min_face_velocity_tenths
    filter_blockage_excessive>max_blocked_filter_pct
  available available_hood_width_mm
  sound fan, damper, display
"""
)
