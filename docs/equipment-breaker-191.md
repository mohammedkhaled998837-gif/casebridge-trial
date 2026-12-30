# Equipment / facilities / safety breaker (task 191)

Probe on main b35e92d, different data, hand totals: premises 1 (4 rooms),
extinguishers FE-1 (defaults) + FE-2 (9kg, last test 2025-01-10, interval
365 -> due 2026-01-10 by hand, matched), premises checks fire due
2026-01-15 + gas due 2026-02-20, urgent job due 2026-01-22, critical
near-miss INC-1 reported 2026-01-01 with action due 2026-01-05.
Probe exit=0; script ~/workspace/tmp-equip191/probe.py.

## Defects

1. **No screen path at all:** grep equipment/facilities/premises/safety
   in screen.py = 0. A screen-only clinic cannot register or test
   equipment, schedule premises checks, report maintenance, or log a
   safety incident — despite dozens of equipment domains in commands.
2. **Invented register defaults:** FE-1 added with only a code got
   capacity_kg=6, min_pressure=100 (10 bar), interval=365,
   last_test_on=null, next due null yet test_overdue=true. No clinic
   choice, no named source at entry; schema interval default is 182
   while handler default is 365 (equipment_specs_extinguishers_water_heaters), so the same unit
   states two intervals depending on path.
3. **Future test clears overdue:** FE-2 test dated 2027-06-01 accepted;
   list as-of 2026-02-02 shows last=2027-06-01 due=2028-05-31
   overdue=false. A typo'd year hides a due extinguisher for a year.
4. **Future completion accepted:** premises fire check completed
   done_on=2027-01-01 (due 2026-01-15) and urgent maintenance job
   "Blocked fire exit" done on=2027-01-01; facilities report as-of
   2026-02-01 then shows overdue_checks=0 open_jobs=0 overdue_jobs=0 —
   tomorrow's paperwork erases today's overdue safety work.
5. **Safety triage targets invented:** TRIAGE_TARGET_DAYS critical=1
   high=3 medium=7 low=14 hard-coded, no clinic choice or source.
   Adding a corrective action moved INC-1 reported->action_plan with
   investigator still null, so triage_overdue=false despite critical
   incident from 2026-01-01 never investigated; overdue_actions=1.
6. **Facilities windows invented:** checks_due_30d hard-coded +30 days
   and leases_ending_180d in report-facilities, no clinic choice.

## Passed under attack

Duplicate extinguisher code refused by name; pass with pressure 50 <
min 100 and hose failed refused ("a pass requires measured values
within the stated limits"); backdated test refused; tester 999 not
found; decommissioned extinguisher cannot test and cannot decommission
twice; duplicate pending premises check refused naming id; closing a
safety incident with 1 open corrective action refused by name.

Unmeasured: real browser = ?, full test = ? (forbidden until defects
closed), merge = ? at sole merger.
