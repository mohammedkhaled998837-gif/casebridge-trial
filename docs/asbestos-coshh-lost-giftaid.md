# Asbestos, COSHH, lost property, Gift Aid

Operations only. These registers coordinate premises safety, found
property and donation reclaim administration; none of them records
case content or gives legal advice.

## Asbestos register

`asbestos-material-add` registers ceiling tiles, pipe lagging, floor
tiles, roof sheets, textured coatings and boards with a condition and
an inspection interval; poor or damaged material starts
action-required. `asbestos-inspection` records the condition found:
poor or damaged material cannot be inspected and left silent, the
inspection must require an action and name it, and the material stays
action-required until a remedied inspection finds it sound.
`asbestos-encapsulate` seals sound material (damaged material must be
remedied or removed, not sealed over) and `asbestos-remove` records
removal with its detail. The next inspection due date is derived from
the last inspection plus the interval. `report-asbestos` shows
action-required, damaged, overdue, due-soon and never-inspected
materials. Location and removal detail never appear in reports or CSV
exports.

## COSHH chemicals

`chemical-add` registers a product with its hazard class, container
stock, expiry date and assessment interval. Stock only moves through
`chemical-stock-move` with a named reason and can never go negative;
quarantined or expired stock cannot be drawn on.
`chemical-assessment` records whether controls are in place for an
exposure route: missing controls must name the action and quarantine
the chemical until a later assessment finds controls in place, and
expired stock cannot be assessed satisfactory. `chemical-dispose`
records disposal and zeroes the stock. `report-coshh` shows
quarantined, expired, expiring-soon, assessment-overdue,
never-assessed and out-of-stock chemicals. Storage and disposal
detail never appear in reports or CSV exports.

## Lost property

`lost-property-add` registers a found item by category with a stated
retention period; the disposal deadline is derived from the found
date, and valuables (90 days) and documents (30 days) carry minimum
retention periods. `lost-property-return` returns an item only to a
named owner whose identity was checked. `lost-property-resolve`
disposes of or donates an item only once the retention deadline has
passed; perishable and hazardous items may be disposed of immediately
with the reason recorded, and can never be donated.
`report-lost-property` shows retention-passed and deadline-soon items,
the longest-stored items, stored counts by category and the return
rate. Location, description, owner and resolution detail never appear
in reports or CSV exports.

## Gift Aid claims

`gift-aid-claim-create` batches every received donation in a stated
period that carries a Gift Aid declaration and has not already been
claimed; each donation can only ever be in one live claim. The
reclaim is derived at the basic rate, 25p per pound rounded to the
nearest penny, never typed in. A claim cannot be submitted before its
period ends. `gift-aid-claim-payment` records payments up to the
reclaim total, marking the claim part-paid until the balance lands;
overpayment is refused. `gift-aid-claim-reject` requires the reason
and releases the donations so they can be claimed again once
corrected, as does cancelling a draft claim; a part-paid claim cannot
be rejected. `report-gift-aid` shows unclaimed declared donations and
the reclaim available, claims awaiting payment with days since
submission, and claimed/paid/outstanding totals. Rejection detail
never appears in reports or CSV exports.
