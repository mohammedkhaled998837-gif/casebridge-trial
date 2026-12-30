# Breaker 122 — print/export privacy masking (errors only)

Base: main a762c54 worktree. Hand totals: persons 2, income
123456+234567=358023 cents; intakes 1 (second rejected issue_area).

## Defects

1. **Export onto a pre-existing file keeps loose permissions.**
   `csv_import.write_csv_export` (csv_import.py:491) and
   `transfer.write_export` open with mode 0o600, which only applies on
   creation; no fchmod. Probe: pre-existing `persons-out.csv` 0644
   stayed 0644 after screen end-day export with full names, income,
   contact; pre-existing intakes/persons CSV 0666 stayed 0666 after
   CLI-style export, intakes including free-text summary
   ("SECRET eviction at 12 Hidden Street..."). Docstring/CLI claim
   owner-only 0600 — false when the file already exists (the normal
   case from the second end-day on, or a file the user touched).
2. **No masked/redacted export option.** Screen end-day always writes
   full persons (name, language, household, income, contact);
   csv-export entities include intakes summary free text and persons
   contact/income. No choice to mask contact/income/summary for
   sharing with a partner/funder; only funder aggregate is anonymised.
3. **Funder report totals defeat suppression.** Threshold 5, one
   housing intake: every cell suppressed, but `intakes_total=1`
   (reports.py intakes_total/matters_closed_total, and CSV totals
   rows) is never suppressed, so the single suppressed cell is
   exactly revealed. `median_days_to_close` likewise unsuppressed
   for a single closed matter.
4. **No print view.** Page has no `@media print` CSS (screen.py
   _a11y_page style): printing prints all ~23 forms; a preview
   result message (first rows incl. contact/income, screen.py
   import-preview shown rows) prints verbatim. No masked print
   summary for a paper file.

## Held

Fresh export/backup files are 0600; formula-injection escaping on
phone `+2012...`; funder cells themselves suppressed under
threshold; screen page itself shows no person secrets/income/contact
by default; backup.json 0660 already known T113, not recounted.

Unmeasured: real browser print/PDF = ?; full test = ? (defects open).
