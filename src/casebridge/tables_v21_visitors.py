"""Schema migration v21: visitors, post room, first aid, utilities.

Operations only. The visitor log records who is on site, their host
and badge so an evacuation rollcall can be produced; visitor names
and organisations never export as a CSV register or appear in
reports. The post room records outgoing mail and courier dispatches
and the franking balance; tracking and proof references never
export. First-aid equipment records kits, defibrillators and eye
wash stations, their checks and uses so a failed or used kit is not
relied on. Utility meters record readings and bills so usage and
bill variance are derived from stated tariffs, never typed in;
meter serials never export.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V21: tuple[Table, ...] = parse_tables(
    """
visitor_visits private=visitor_name,organisation,note
  premises_id>@premises? host_staff_id>@staff visitor_name! organisation= purpose_kind=appointment
    badge_code! escort_required#0 signed_in_at! expected_out_at signed_out_at status=on_site note=
  index idx_visitor_visits(status, signed_in_at)
mail_dispatches private=tracking_ref,proof_ref,return_reason,note
  code!u kind=letter service=standard matter_id>@matters? person_id>@persons?
    supplier_id>@suppliers? prepared_by_staff_id>@staff sent_by_staff_id>@staff? postage_cents#0
    tracking_ref= proof_ref= expected_delivery_on sent_on delivered_on status=prepared
    return_reason= note=
  index idx_mail_dispatches(status, expected_delivery_on)
franking_credits
  topped_up_by_staff_id>@staff topped_up_on! amount_cents# note=
  index idx_franking_credits(topped_up_on)
first_aid_equipment private=location_detail,note
  code!u kind=kit premises_id>@premises? location_detail= status=in_service installed_on
    pads_expiry_on battery_expiry_on check_interval_days#30 last_checked_on restock_required#0
    note=
  index idx_first_aid_equipment(status, kind)
first_aid_checks private=missing_items,note
  equipment_id>@first_aid_equipment checked_by_staff_id>@staff checked_on! outcome=pass
    missing_items= restocked#0 note=
  index idx_first_aid_checks(equipment_id, checked_on)
first_aid_uses
  equipment_id>@first_aid_equipment reported_by_staff_id>@staff used_on! note=
  index idx_first_aid_uses(equipment_id, used_on)
utility_meters private=meter_serial,note
  code!u premises_id>@premises? supplier_id>@suppliers? utility=electricity meter_serial= unit=kwh
    dial_digits#0 tariff_cents_per_unit#0 standing_charge_cents_per_day#0 status=active note=
  index idx_utility_meters(status, utility)
meter_readings
  meter_id>@utility_meters recorded_by_staff_id>@staff read_on! reading_value# source=actual note=
  index idx_meter_readings(meter_id, read_on)
  constraint UNIQUE(meter_id, read_on)
utility_bills
  meter_id>@utility_meters period_start! period_end! billed_units#0 billed_cost_cents#0
    estimated#0 due_on paid_on status=unpaid note=
  index idx_utility_bills(meter_id, period_start)
"""
)
