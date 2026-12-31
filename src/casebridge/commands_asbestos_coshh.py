"""Round-24 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import asbestos, coshh, gift_aid, lost_property
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (asbestos, """
        asbestos-material-add: register asbestos-containing material
        asbestos-inspection=record_inspection: record a condition inspection
        asbestos-encapsulate=encapsulate_material: encapsulate sound material
        asbestos-remove=remove_material: record removal of material
        asbestos-list=list_materials: list materials with derived inspection due dates
        asbestos-inspection-list: list inspections for one material
        report-asbestos: action required, damaged and overdue materials
        """),
    (coshh, """
        chemical-add: register a COSHH chemical
        chemical-assessment=record_assessment: record a control assessment
        chemical-stock-move: record a stock movement | required reason
        chemical-dispose: record disposal of a chemical
        chemical-list: list chemicals with expiry and assessment dates
        chemical-assessment-list: list assessments for one chemical
        chemical-stock-list=list_stock_moves: list stock moves for one chemical
        report-coshh: quarantined, expired and assessment-overdue chemicals
        """),
    (lost_property, """
        lost-property-add=add_item: register a found item | keep retention_days
        lost-property-return=return_item: return an item to its checked owner
        lost-property-resolve=resolve_item: dispose of or donate after retention
        lost-property-list=list_items: list items with derived retention deadlines
        report-lost-property: retention passed, deadline soon, stored by category
        """),
    (gift_aid, """
        gift-aid-claim-create: batch unclaimed declared donations for a period
        gift-aid-claim-submit: submit a draft claim
        gift-aid-claim-payment=record_payment: record a reclaim payment
        gift-aid-claim-return=record_return: record reclaim given back or taken off after a refund
        gift-aid-claim-reject: reject a claim, releasing its donations
        gift-aid-claim-cancel: cancel a draft claim, releasing its donations
        gift-aid-claim-list: list claims
        gift-aid-claim-items=list_items: list donations in one claim
        report-gift-aid: unclaimed reclaim, awaiting payment, totals
        """),
)
# fmt: on
