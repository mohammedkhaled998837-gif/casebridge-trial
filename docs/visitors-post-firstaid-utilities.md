# Visitors, post room, first aid, utilities

Operations only. These registers coordinate the building and the
post; none of them records case content or gives legal advice.

## Visitor log

`visitor-sign-in` records a visitor, a named staff host, the badge
issued and the expected departure. A badge can be held by only one
visitor at a time, so the on-site list is a reliable evacuation
rollcall. `visitor-extend` moves the expected departure later with
a reason; `visitor-sign-out` closes the visit and derives the
minutes on site. `report-visitors` names overstayed badges and
counts visits by purpose. Visitor names and organisations never
appear in reports or CSV exports.

## Post room

`mail-prepare` records an outgoing letter or parcel by kind and
service; `mail-send` sends it, requiring a tracking reference for
recorded and courier services. Franked postage is paid from a
credit balance topped up with `franking-top-up`: sending franked
mail deducts its postage in the same transaction and the balance
can never go negative. `mail-outcome` records delivered, returned
or lost (a reason is required for the last two). `report-post`
shows delivery-overdue dispatches, postage by service and the
franking balance. Tracking and proof references never export.

## First aid

`first-aid-add` registers kits, defibrillators, eye-wash and
shower stations and burn kits, each with a check interval.
Defibrillator pad and battery expiry dates apply to
defibrillators only. A failed `first-aid-check` takes the item
out of service in the same transaction; only a later pass returns
it. A pass cannot list missing items and a fail must name them.
`first-aid-use` flags the item as needing restock, and a passing
check clears that flag only when it records a restock.
`report-first-aid` shows overdue checks, out-of-service and
restock-required items, and premises without a ready kit or
defibrillator. Location detail never exports.

## Utilities

`meter-add` registers a meter with its tariff and standing charge
stated up front. `meter-reading` records readings that never run
backwards, except across a stated dial rollover, so usage between
actual readings is derived. `utility-bill-add` records a bill for
a period (bills for one meter cannot overlap); the expected cost
is derived from the tariff and period length and the variance is
shown. `utility-bill-outcome` marks a bill paid or disputed (a
dispute needs a note). `report-utilities` shows usage, overdue
and estimated bills and total variance. Meter serials never
export.
