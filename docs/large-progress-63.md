# Large-file progress/wait measured on current main (task-63)

Base: main `6c2ae5d` (2238 commits). Breaker only: errors/measurements,
no fix, no merge (sole merger merges). No full test run.

## Setup
Real HTTP against `screen.serve` on 127.0.0.1, 10,000 persons pasted
CSV 417,851 bytes, income `100000+i` cents i=1..10000.
Hand total: 10000*100000 + 10000*10001/2 = **1,050,005,000 cents**.

## Measured (command output in task-63 sheet)
- Page GET 0.001s, 11,749 bytes; **no `<progress>`, no spinner, no
  onsubmit handler** anywhere in the page.
- Preview **21.859s**: `preview: 10000 data rows (would import 10000,
  fail 0)`. A concurrent GET issued 1s into preview **waited 20.848s**.
- Apply **18.277s**: `imported=10000 failed=0 applied=True`.
  Concurrent GET during apply **waited 17.277s**.
- DB after: persons=10000, income sum=1,050,005,000 = hand total.
- Total user wait ~40.1s for one 10k file (preview dry-run + apply),
  under fleet load; task-45 measured 11.644+12.662=24.3s on 2219.

## Defects found
1. **No progress shown**: preview/apply are one synchronous POST each
   (`screen.py` do_POST -> `screen.handle` -> full dry-run/apply);
   browser shows nothing until the whole import finishes. User cannot
   tell working from hung, and a second click/refresh risks confusion
   (duplicate file is rejected by file_id, but the wait is blind).
2. **Whole screen frozen during import**: server is single-threaded
   `HTTPServer(...).serve_forever()` (`screen.py:661`, not
   ThreadingHTTPServer), so every other request queues behind the
   import — measured 20.8s/17.3s for a plain page GET. A second staff
   member / second tab gets a dead screen for the full import.
3. **Double full-price wait remains**: honest preview = full dry-run,
   then apply redoes the same work; ~40s total measured here.

Correctness held: preview counts = apply counts, totals hand-matched,
nothing doubled. Unmeasured: browser walk = ?, memory peak = ?,
50k rows = ?, full test = ? (forbidden until defects closed).
