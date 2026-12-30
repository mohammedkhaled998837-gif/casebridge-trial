"""Round-34 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
escalator count_tests add_or
  fields capacity_persons_h=6000[100..30000] max_brake_distance_cm=100[10..500]
    max_missing_comb_teeth=2[0..50]
  metrics brake_distance_cm=80[0..1000] missing_comb_teeth=0[0..200]
  flags emergency_stop skirt_switch handrail
  judgements brake_distance_excessive>max_brake_distance_cm
    comb_damage_excessive>max_missing_comb_teeth
  available available_capacity_persons_h
pressure-vessel id=vessel_id interval=365 count_tests add_or
  fields volume_litres=500[10..100000] design_pressure_bar=10[1..400] max_wall_loss_pct=10[1..50]
  metrics test_pressure_bar=10[0..600] wall_loss_pct=2[0..100]
  flags relief_valve drain_valve nameplate
  judgements pressure_short<design_pressure_bar wall_loss_excessive>max_wall_loss_pct
  available available_volume_litres
  functions add_vessel decommission_vessel list_pressure_vessels vessel_report
cold-room add_or
  fields storage_volume_m3=50[1..10000] max_pull_down_minutes=120[5..1440]
    max_door_seal_gap_mm=5[0..50]
  metrics pull_down_minutes=90[0..2880] door_seal_gap_mm=2[0..100]
  flags compressor temperature_alarm light
  judgements pull_down_slow>max_pull_down_minutes door_seal_gap_excessive>max_door_seal_gap_mm
  available available_storage_volume_m3
vehicle-lift add_or
  fields rated_capacity_kg=3500[500..30000] max_arm_wear_pct=10[1..50]
  metrics load_test_kg=3500[0..60000] arm_wear_pct=2[0..100]
  flags safety_lock cable pad
  judgements load_short<rated_capacity_kg arm_worn>max_arm_wear_pct
  available available_capacity_kg
"""
)
