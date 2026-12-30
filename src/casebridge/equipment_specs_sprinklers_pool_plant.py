"""Round-35 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
fire-sprinkler id=sprinkler_id count_tests
  fields protected_area_m2=1000[10..100000] min_pressure_bar=5[1..50]
    max_obstructed_heads=2[0..50]
  metrics pressure_bar=6[0..100] obstructed_heads=0[0..200]
  flags pump alarm_valve gauge
  judgements pressure_short<min_pressure_bar obstruction_excessive>max_obstructed_heads
  available available_protected_area_m2
  functions add_sprinkler decommission_sprinkler list_fire_sprinklers sprinkler_report
pool-plant interval=30 count_tests
  fields pool_volume_m3=250[1..10000] min_free_chlorine_tenths=10[0..100]
    max_combined_chlorine_tenths=10[0..100]
  metrics free_chlorine_tenths=15[0..200] combined_chlorine_tenths=3[0..200]
  flags circulation_pump dosing gauge
  judgements chlorine_low<min_free_chlorine_tenths
    combined_chlorine_excessive>max_combined_chlorine_tenths
  available available_pool_volume_m3
scaffold-tower interval=30
  fields rated_capacity_kg=450[10..5000] max_damaged_boards=1[0..20]
  metrics load_test_kg=450[0..10000] damaged_boards=0[0..100]
  flags guardrail castor_brake tag
  judgements load_short<rated_capacity_kg board_damage_excessive>max_damaged_boards
  available available_capacity_kg
welding-set
  fields rated_current_a=200[10..1000] min_insulation_mohm=5[1..1000] max_damaged_cables=0[0..20]
  metrics insulation_mohm=50[0..10000] damaged_cables=0[0..100]
  flags earth_clamp thermal_cutout display
  judgements insulation_low<min_insulation_mohm cable_damage_excessive>max_damaged_cables
  available available_current_a
"""
)
