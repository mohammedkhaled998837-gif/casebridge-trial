"""Schema migration v25: asbestos, COSHH, lost property, Gift Aid.

Operations only. Asbestos-containing materials record condition
inspections so damaged material demands action, never silence. COSHH
chemicals record stock, expiry and control assessments. Lost property
is held for a stated retention period before disposal. Gift Aid claims
batch declared donations once, with the reclaim derived from the
donation amounts. Location, description, owner and rejection detail
never export as CSV registers.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V25: tuple[Table, ...] = parse_tables(
    """
asbestos_materials private=location_detail,removal_detail,note
  code!u kind=ceiling_tile premises_id>@premises? location_detail= condition=good status=in_situ
    inspection_interval_days#365 last_inspected_on removed_on removal_detail= note=
  index idx_asbestos_materials(status, condition)
asbestos_inspections private=action_detail,note
  material_id>@asbestos_materials inspected_by_staff_id>@staff inspected_on! condition_found=good
    action_required#0 action_detail= remedied#0 note=
  index idx_asbestos_inspections(material_id, inspected_on)
chemicals private=storage_detail,disposal_detail,note
  code!u product_name= hazard_class=irritant premises_id>@premises? storage_detail= status=in_use
    containers#0 expires_on assessment_interval_days#365 last_assessed_on disposed_on
    disposal_detail= note=
  index idx_chemicals(status, hazard_class)
chemical_assessments private=action_detail,note
  chemical_id>@chemicals assessed_by_staff_id>@staff assessed_on! exposure_route=skin
    controls_in_place#1 outcome=satisfactory action_detail= note=
  index idx_chemical_assessments(chemical_id, assessed_on)
chemical_stock_moves
  chemical_id>@chemicals moved_by_staff_id>@staff moved_on! delta_containers# reason= note=
  index idx_chemical_stock_moves(chemical_id, moved_on)
lost_property_items private=location_detail,description_detail,owner_detail,resolution_detail,note
  reference!u category=other found_on! found_by_staff_id>@staff premises_id>@premises?
    location_detail= description_detail= status=stored retention_days#90 owner_detail= resolved_on
    resolution_detail= note=
  index idx_lost_property(status, category)
gift_aid_claims private=rejection_detail,note
  reference!u period_start! period_end! status=draft donation_count#0 donation_total_cents#0
    reclaim_total_cents#0 submitted_on paid_on paid_cents#0 rejection_detail= note=
  index idx_gift_aid_claims(status, period_end)
gift_aid_claim_items private=
  claim_id>@gift_aid_claims donation_id>@donations!u amount_cents# reclaim_cents#
  index idx_gift_aid_items(claim_id)
"""
)
