"""Round-38 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
commercial-oven interval=90 count_tests
  fields trays=10[1..100] min_oven_temp_c=180[50..350] max_temp_deviation_c=15[1..100]
  metrics oven_temp_c=200[0..400] temp_deviation_c=5[0..200]
  flags thermostat door_seal display
  judgements oven_temp_low<min_oven_temp_c temp_deviation_excessive>max_temp_deviation_c
  available available_trays
ice-machine interval=90 count_tests
  fields output_kg_per_day=50[1..2000] min_output_kg=40[1..2000] max_scale_buildup_pct=25[1..100]
  metrics output_kg=48[0..3000] scale_buildup_pct=5[0..100]
  flags compressor condenser display
  judgements output_low<min_output_kg scale_buildup_excessive>max_scale_buildup_pct
  available available_output_kg_per_day
stairlift
  fields capacity_kg=125[50..500] max_travel_time_seconds=90[10..600] max_damaged_parts=1[0..20]
  metrics travel_time_seconds=60[0..1200] damaged_parts=0[0..50]
  flags brake safety_sensor call_button
  judgements travel_time_excessive>max_travel_time_seconds damage_excessive>max_damaged_parts
  available available_capacity_kg
window-cradle
  fields platform_length_mm=6000[1000..20000] min_load_test_kg=240[50..2000]
    max_damaged_strands=2[0..50]
  metrics load_test_kg=250[0..3000] damaged_strands=0[0..100]
  flags brake overspeed_governor beacon
  judgements load_test_low<min_load_test_kg strand_damage_excessive>max_damaged_strands
  available available_platform_length_mm
"""
)
