# Large file measured on current main (task-45)

Base: main `2248b35` (2219 commits). Breaker only: errors/measurements,
no fix, no merge (sole merger merges). No full test run.

## Setup

10,000 persons through the screen path (`Screen.handle`
`/import-preview` then `/import-apply`), file 478,957 bytes.
Income per row `100000 + i` cents for i=1..10000.
Hand total: 10000*100000 + 10000*10001/2 = **1,050,005,000 cents**.

## Measured (command output in task-45 sheet)

- preview: **11.644s**, `preview: 10000 data rows (would import 10000,
  fail 0)`, response 240 chars (summary, not a giant page).
- apply: **12.662s**, `imported=10000 failed=0 applied=True`.
- DB after apply: persons=10000, income sum=1,050,005,000 = hand total.
- Same file again: preview 0.065s `(would import 0, fail 1)`, apply
  rejected "this exact file was already applied ... refusing to apply
  it twice"; count stays 10000, never doubled.

## Defect / cost found

Preview now dry-runs the whole import, so a 10k file costs the user
~24.3s total (11.6s preview + 12.7s apply) with no progress shown.
Correctness is right (preview errors = apply errors, duplicate file
rejected fast), but the double full-price wait is the remaining
large-file cost on current main. Earlier breaker at pre-fix base
measured preview 0.025s / apply 20.214s; preview got honest but slow.

Unmeasured: browser walk = ?, memory peak = ?, 50k rows = ?,
full test = ? (forbidden until defects closed).
