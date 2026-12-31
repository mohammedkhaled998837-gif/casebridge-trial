# Reading a closed month

Use the same report day and the same clinic choices when checking a
month again. A change to a target can change which entries a report
flags. Keep the original report and the choices used to prepare it.

## Corrections

Use the ID of the expense or cash transaction and give what is wrong: the
full corrected amount, the category or the description. What you leave out
stays as it was. The examples assume a currency with two decimal places.

```text
grant-expense-correct 1 --amount-cents 1150 --reason "Amount on receipt"
petty-transaction-correct 3 --amount-cents 5.70 --reason "Amount on receipt"
grant-expense-correct 2 --category staff --reason "Wrong budget line"
```

The original row remains visible. The replacement has the same purchase
day, a link in `corrects_id` and today's date in `posted_on`. A second
correction using the original ID follows the links to the latest row.
The reversal and replacement succeed or fail together. A period containing
the correction alone shows the difference, which may be negative.

| Record | Before correction | After correction | Change in the correction period |
|---|---:|---:|---:|
| Grant spend including 333.33 of other costs | 1,583.33 | 1,483.33 | −100.00 |
| Cash after a 150.00 top-up and other spending of 23.45 | 119.05 | 120.85 | +1.80 |

A plain void is still available for an entry that should disappear from
the void date onward. A matching backdated repeat after a single void on
the current day can be linked automatically. The match uses the grant or
float, purchase date, description, category and, for cash, movement kind.

Any other backdated entry is held back when a voided entry of the same
grant or float has no replacement yet and has the same purchase date, the
same description or the same receipt. Answer with `--replaces ID` if it is
that purchase typed again, for example in other words, on another budget
line or with the right purchase date. It then counts from today. Answer
with `--separate` if it is another purchase. It then counts from its own
purchase date.

Disbursement and client expense reversals stay on the same record.
Record the replacement decision or payment on or after the reversal.
Supplier credit notes, order cancellations, travel withdrawals and
donation refunds are separate operations with their own records.

## Refunded donations

A refund names the affected Gift Aid claim. A draft drops the item.
Submitted and paid claims retain their original figures. An affected
claim shows the amount still collectible separately from the amount
to return. Use `report-gift-aid` and `report-attention` to follow the
repayment. After returning 25.00 on a refunded gift of 100.00, record
`gift-aid-claim-return 1 --amount-cents 25` for claim 1. Partial returns
reduce the balance on the day given back.

## Which day counts

| Register | What to compare across two dates |
|---|---|
| Programmes, grants, budgets, instalments and funder figures | Expenses posted and reversed by the cut-off, receipts and volunteer hours |
| Petty cash | Opening, closing, movements, counts and outstanding variances |
| Donations, appeals, pledges and Gift Aid | Receipt, thanking, refund, claim creation, membership, submission, payments and returns |
| Disbursements, client expenses and staff travel | Decisions, payments, reversals, recoveries, write-offs and withdrawals |
| Suppliers, contracts, orders and invoices | Notice, closure, approval, cancellation, disputes and payment |
| Panels, training and timesheets | Expense decisions, place commitments, attendance, submission and approval |
| Assets, stocktakes, insurance and licences | Disposal, checks, claims, settlement, renewal and access changes |
| Post, translation and agency interpreting | Franking credits and dispatch, delivery cost and completed booking cost |
| Facilities, meters, bills and equipment | Service checks, readings, overdue work, disputes, inspection and retirement |
| Cases and rota | Intake and matter status, open referrals, appointments, documents, deadlines, shifts and swaps |

For `matter-costs`, `paid_cents` is the disbursement subtotal.
`total_paid_cents` adds paid client expense claims and staff travel.
Recoveries, write-offs and amounts awaiting payment remain separate.

## Older files

Schema 51 adds the posting links and dates, Gift Aid movements and
prior reporting fields for status changes. Those facts could not be
stored in the earlier format. An older claim carries forward its known
cumulative payment and last payment date. A recorded refund on an old
draft releases the gift. Earlier individual payment dates and overwritten
states cannot be recovered where the old file never recorded them.
