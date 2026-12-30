"""Round-40 equipment specs: the one declaration each round unit derives from.

Parser commands, dispatch handlers, schema DDL, CSV registers, transfer
columns, attention buckets and health counts for these domains are built
by equipment_common from SPECS, and their lifecycle bodies by
equipment_engine; edit facts here, nowhere else.
"""

from .equipment_common import EquipmentSpec, parse_specs

SPECS: tuple[EquipmentSpec, ...] = parse_specs(
    """
rainwater-tank count_tests
  fields capacity_litres=5000[100..100000] min_stored_level_litres=1000[0..100000]
    max_filter_blockage_pct=50[1..100]
  metrics stored_level_litres=3000[0..100000] filter_blockage_pct=10[0..100]
  flags pump overflow_valve gauge
  judgements stored_level_low<min_stored_level_litres
    filter_blockage_excessive>max_filter_blockage_pct
  available available_capacity_litres
pressure-washer count_tests
  fields flow_litres_per_minute=12[1..100] min_outlet_pressure_bar_tenths=100[1..500]
    max_hose_damage_count=2[0..50]
  metrics outlet_pressure_bar_tenths=120[0..500] hose_damage_count=0[0..50]
  flags pump trigger gauge
  judgements outlet_pressure_low<min_outlet_pressure_bar_tenths
    hose_damage_excessive>max_hose_damage_count
  available available_flow_litres_per_minute
dehumidifier
  fields extraction_litres_per_day=20[1..500] min_extraction_rate_litres_per_day=10[1..500]
    max_tank_level_pct=90[1..100]
  metrics extraction_rate_litres_per_day=16[0..500] tank_level_pct=40[0..100]
  flags compressor humidistat display
  judgements extraction_rate_low<min_extraction_rate_litres_per_day
    tank_level_excessive>max_tank_level_pct
  available available_extraction_litres_per_day
water-cooler interval=90
  fields flow_litres_per_hour=30[1..500] min_flow_rate_litres_per_hour=15[1..500]
    max_outlet_temp_c=12[1..40]
  metrics flow_rate_litres_per_hour=25[0..500] outlet_temp_c=8[0..60]
  flags chiller pump display
  judgements flow_rate_low<min_flow_rate_litres_per_hour outlet_temp_excessive>max_outlet_temp_c
  available available_flow_litres_per_hour
"""
)
