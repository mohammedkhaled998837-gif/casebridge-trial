# Search / filter / report accuracy breaker (task 146)

Base main `69ffba8` (2262 commits). Breaker only: no fix, no merge, no full test.
Different data, hand totals: 5 persons (Arabic duplicate أحمد سمير ×2 + Latin twin
Ahmed Samir, Sara Haddad, منى خالد; income hand 100000+200000+300000+50000+150000
= 800000), 6 intakes on 2026-01-01/01-10/01-15/01-20/01-31/02-01
(housing×3, immigration, family, consumer; accepted 3, declined 1, screening 1,
new 1), matters open 1 / on_hold 1 / closed 1 (Layla cap 2, Omar cap 4),
deadlines pending 4 (due 02-09 overdue, 02-10 today, 02-17 horizon, 02-18 beyond)
+ 1 resolved. Probe: 28/33 checks pass.

## Held exactly

- Lists: persons 5 income 800000; intakes all 6, accepted 3, declined 1;
  matters open/on_hold/closed 1/1/1, lead Layla 2; deadlines pending 4;
  person order by name and intake order by received_on exact.
- Summary 2026-02-10: intakes {accepted 3, declined 1, screening 1, new 1},
  matters {open 1, on_hold 1, closed 1}, deadlines pending 4 overdue 1,
  documents outstanding 8 (open+on_hold housing checklists 4+4, closed excluded).
- Caseload: Layla open 1 closed 1 utilisation 50.0 (cap 2); Omar open 1
  (on_hold counts open) utilisation 25.0 (cap 4).
- Funnel Jan inclusive boundaries: total 5, acceptance 60.0%,
  status {accepted 3, screening 1, new 1}, eligibility {within 4, unassessed 1};
  Feb total 1 declined/over; empty period total 0 acceptance 0.0.
- Deadline report: within 7 overdue 1 upcoming 2 (today + horizon inclusive);
  within 0 upcoming 1 (today); within -1 refused named; due_before invalid
  date refused named ISO example.
- Funder Jan: intakes_total 5, housing cell suppressed below threshold 5,
  closed total 1, median days to close 9 (2026-01-11 → 01-20 hand).

## Defects

1. **No search at all, and person-list dumps everyone with income/contact.**
   `person-list --help` has no options; screen.py has zero search/بحث.
   Finding one أحمد سمير among duplicates (or any client in a 10k import)
   means listing every person with `monthly_income_cents` and `contact`
   fields, no name/language filter, no limit/pagination. Intake list filters
   status only (no person/issue/date), matter list status/lead only.
2. **Invalid filter values silently return empty, indistinguishable from
   "none".** `intake-list --status bogus` → 0 rows, no error;
   `--status ACCEPTED` (case) → 0 instead of 3 or a named refusal;
   `matter-list --lead-staff-id 999` → 0, staff-not-found never named.
   A typo reads as "no clients waiting" — the all-wrong-silence shape in
   filter form. Status/lead filters are raw `eq` clauses with no choice or
   parent validation (listing.py declares choice/parent filter kinds unused here).
3. **`due-before` is inclusive despite its name.** Pending deadlines with
   `--due-before 2026-02-10` returned 2 (due 02-09 and due 02-10); strict
   before hand count is 1. Clause is `d.due_on <= ?` in matters_records.py.
   A user asking "due before Friday" gets Friday's deadlines too, silently.
4. **Funnel since > until silently totals 0.** `report-funnel --since
   2026-02-01 --until 2026-01-01` → total 0 acceptance 0.0, no refusal;
   funder_report validates this exact case ("until cannot be before since")
   but intake_funnel does not. Swapped dates read as an empty month.
5. **Caseload erases deactivated staff history.** Deactivating Sana (no
   matters) removed her row entirely (`WHERE s.active = 1`); a leaver with
   only closed matters likewise vanishes, so closed-work history by person
   cannot be reported after deactivation. Open counts are correct; the
   closed column is unreachable for inactive staff.

Not recounted: funder totals/median small-cell leak (T122), large-file wait
(T63), preview counts (fixed, re-verified T101).

Unmeasured: real browser search experience = ? (no search exists to walk),
full test = ? (forbidden until defects close), merge = ? (sole merger).
