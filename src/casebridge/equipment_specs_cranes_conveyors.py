"""Round-33 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
overhead-crane id=crane_id count_tests add_or
  fields rated_capacity_kg=5000[100..100000] max_rope_wear_pct=10[1..50]
  metrics load_test_kg=5000[0..200000] rope_wear_pct=2[0..100]
  flags brake limit_switch horn
  judgements load_short<rated_capacity_kg rope_worn>max_rope_wear_pct
  available available_capacity_kg
  functions add_crane decommission_crane list_overhead_cranes crane_report
conveyor-belt id=conveyor_id count_tests add_or
  fields rated_throughput_kg_h=2000[10..100000] max_belt_wear_pct=20[1..90]
  metrics throughput_kg_h=2000[0..200000] belt_wear_pct=5[0..100]
  flags emergency_stop guard tracking
  judgements throughput_short<rated_throughput_kg_h belt_worn>max_belt_wear_pct
  available available_throughput_kg_h
  functions add_conveyor decommission_conveyor list_conveyor_belts conveyor_report
roller-shutter id=shutter_id add_or
  fields opening_width_cm=300[50..2000] opening_height_cm=300[50..2000]
    max_closing_force_n=400[50..5000] max_damaged_slats=2[0..50]
  metrics closing_force_n=300[0..10000] damaged_slats=0[0..200]
  flags safety_edge brake photocell
  judgements force_excessive>max_closing_force_n slats_damaged>max_damaged_slats
  available available_opening_cm2
  functions add_shutter decommission_shutter list_roller_shutters shutter_report
waste-compactor id=compactor_id add_or
  fields rated_capacity_kg=1000[50..50000] max_hydraulic_pressure_bar=200[10..1000]
  metrics load_test_kg=1000[0..100000] hydraulic_pressure_bar=160[0..2000]
  flags interlock ram beacon
  judgements load_short<rated_capacity_kg pressure_excessive>max_hydraulic_pressure_bar
  available available_capacity_kg
  functions add_compactor decommission_compactor list_waste_compactors compactor_report
"""
)
