"""Round-39 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
mobility-scooter count_tests
  fields range_km=30[1..200] min_battery_range_km=20[1..200] max_tyre_wear_pct=60[1..100]
  metrics battery_range_km=28[0..300] tyre_wear_pct=10[0..100]
  flags brake steering light
  judgements battery_range_low<min_battery_range_km tyre_wear_excessive>max_tyre_wear_pct
  available available_range_km
hearing-loop count_tests
  fields seats_covered=40[1..1000] min_field_strength_ma_per_m=100[10..1000]
    max_background_noise_db=50[1..120]
  metrics field_strength_ma_per_m=120[0..2000] background_noise_db=35[0..150]
  flags amplifier loop_cable sign
  judgements field_strength_low<min_field_strength_ma_per_m
    background_noise_excessive>max_background_noise_db
  available available_seats_covered
water-softener interval=90
  fields flow_litres_per_minute=25[1..500] min_salt_level_pct=20[1..100]
    max_output_hardness_mg_l=80[1..1000]
  metrics salt_level_pct=60[0..100] output_hardness_mg_l=40[0..2000]
  flags resin_tank control_valve display
  judgements salt_level_low<min_salt_level_pct output_hardness_excessive>max_output_hardness_mg_l
  available available_flow_litres_per_minute
heat-pump
  fields heating_kw=12[1..500] min_cop_tenths=30[10..100] max_refrigerant_leak_grams=50[1..5000]
  metrics cop_tenths=38[0..150] refrigerant_leak_grams=5[0..10000]
  flags compressor fan display
  judgements cop_low<min_cop_tenths refrigerant_leak_excessive>max_refrigerant_leak_grams
  available available_heating_kw
"""
)
