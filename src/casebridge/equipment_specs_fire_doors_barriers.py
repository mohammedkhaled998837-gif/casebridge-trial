"""Round-37 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
fire-door count_tests
  fields door_width_mm=900[300..3000] max_gap_mm=4[1..50] max_damaged_seals=0[0..20]
  metrics gap_mm=3[0..100] damaged_seals=0[0..50]
  flags closer latch signage
  judgements gap_excessive>max_gap_mm seal_damage_excessive>max_damaged_seals
  available available_door_width_mm
car-park-barrier count_tests
  fields boom_length_mm=4000[1000..12000] max_closing_force_n=150[10..1000]
    max_damaged_parts=1[0..50]
  metrics closing_force_n=100[0..2000] damaged_parts=0[0..200]
  flags motor safety_loop beacon
  judgements closing_force_excessive>max_closing_force_n damage_excessive>max_damaged_parts
  available available_boom_length_mm
commercial-dishwasher interval=90
  fields racks_per_hour=30[1..500] min_wash_temp_c=55[30..100] max_cycle_minutes=3[1..60]
  metrics wash_temp_c=60[0..120] cycle_minutes=2[0..120]
  flags heater pump display
  judgements wash_temp_low<min_wash_temp_c cycle_time_excessive>max_cycle_minutes
  available available_racks_per_hour
laundry-dryer interval=90
  fields capacity_kg=15[1..200] max_exhaust_temp_c=70[30..150] max_lint_blockage_pct=25[0..100]
  metrics exhaust_temp_c=55[0..200] lint_blockage_pct=5[0..100]
  flags drum overheat_cutout display
  judgements exhaust_temp_high>max_exhaust_temp_c lint_blockage_excessive>max_lint_blockage_pct
  available available_capacity_kg
"""
)
