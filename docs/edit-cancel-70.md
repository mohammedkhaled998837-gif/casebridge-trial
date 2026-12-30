# Breaker: edit/cancel every screen action (task-70)

Base main `6c2ae5d` (2238 commits). Different data: August 2026 clinic,
persons Hana Samir / Karim Adel, staff Mona Adel / Omar Fathy / Sara Nabil.
Each screen action was done with a mistake, then fixing/cancelling it was
attempted from screen forms only (`Screen.handle`, same code HTTP uses).
Errors only; no fix, no merge, no full test.

## Form inventory (measured)

23 forms; edit/cancel/undo/reopen/reverse forms: only `/edit-person`
and `/cancel-appointment`.

## What can be fixed/cancelled

- Clinic choices: re-save corrected values works.
- Person name/contact: `/edit-person` works.
- Appointment: cancel works, cancel twice refused, rebook new time works.
- Expense/disbursement before decision: reject with note acts as cancel,
  then a corrected claim can be submitted (75000 rejected, 7500 paid).
- Backup/restore: restore is live, confirm-gated, repeatable, previous
  database kept (`before-restore.db`, `before-restore-2.db`);
  total_rows=20 both times, changed name reverted.

## Defects — action cannot be fixed or cancelled from the screen

1. **Staff**: wrong languages (`ar`, meant `ar,fr`) cannot be edited;
   re-adding is refused as duplicate. No edit/deactivate staff form, so a
   mistyped name/role/languages is permanent and consumes capacity.
2. **Interpreter**: wrong languages cannot be edited; re-adding silently
   creates a second interpreter (Piotr Ziel id=1 `pl`, id=2 `ar,pl`) —
   duplicate people, and bookings may pick the wrong one.
3. **Imported person fields**: edit-person fixes name/contact only.
   Wrong income (999999, meant 199999), household size or language from
   an applied import cannot be corrected; no un-import. Eligibility
   screening then uses the wrong income permanently.
4. **Edit-person wipes contact**: submitting with empty contact silently
   clears it (`hana2@example.org` -> `''`); the form does not show the
   current contact, so fixing a name alone erases contact. Also
   `person_id=abc` raises raw English `ValueError`, not a named field error.
5. **Intake**: wrong summary/issue area/received date cannot be edited
   or cancelled; re-screening with the right screener is refused
   ("already screened"), so a wrong screening result stands.
6. **Matter**: wrong title/lead/opened date from accept cannot be edited;
   no un-accept. Final state still `WRONG title`.
7. **Deadline**: wrong due date (2026-08-20, meant 08-25) cannot be
   edited or cancelled; adding a corrected one leaves both pending, so
   attention/end-day will chase the wrong date too.
8. **Document**: wrong received date cannot be fixed (re-receive refused);
   wrong verifier cannot be fixed (re-verify refused). No un-receive /
   un-verify form.
9. **Decisions are one-way**: rejected expense cannot be un-rejected,
   approved expense/disbursement cannot be un-approved (decide again
   refused in both directions). A mistaken approval can only proceed to
   payment or sit approved forever.
10. **Payments cannot be reversed**: paid expense (7500) and paid
    disbursement (48000, wrong amount approved by mistake) have no
    reverse/refund form; paying again is refused, so a wrong payment is
    permanent in the records.
11. **Close matter cannot be reopened**: mistaken close is final; no
    reopen form, and adding a deadline afterwards is refused because the
    matter is closed. Work on a wrongly closed matter is stuck.
12. **Backup overwrites silently**: second `/backup` replaces the only
    `backup.json` with no version choice or warning; restore can only go
    to the latest backup, never an earlier one.

## Proof

Probe exit=0. Key lines: forms inventory above; staff duplicate refused;
interpreter duplicated id=1/id=2; PERSONS income stays 999999 and contact
wiped to `''`; re-screen refused; DEADLINES both pending 08-20 and 08-25;
expense/disbursement decide-again and pay-again refused; restore
total_rows=20 twice; close again refused, deadline after close refused;
MATTER `(1, 'WRONG title', 'closed', 1)`.
Full output summarized in `~/workspace/tasks/task-70.md`.
Unmeasured: real browser walk = ?, full test = ? (forbidden until defects closed).
