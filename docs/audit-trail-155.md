# Casebridge breaker audit trail who/when (task-155)
Base main 2e0cf32 (2264 commits). Breaker only: no fix, no merge, no full test.
Probe: live screen HTTP on 127.0.0.1 + CLI + sqlite inspection, different data.
Hand totals: screen import 1 person income 210000 edited to 999999; backup rows=3
(staff 2 + person 1); after restore persons=1 income sum=999999; CLI forged
adds 2 persons x100000, persons=3 income sum=1,199,999 by hand.

## Passed
- staff.add, person.add, csv.import (detail imported/failed/file_id), person.update audited.
- CLI blank --actor rejected: "actor must be a non-blank string" exit 2.
- audit-list CLI lists newest first with actor/action/entity/detail/created_at.

## Defects
1. WHO missing on screen: every screen action actor="screen" (screen.py ACTOR).
   Two staff (Layla attorney, Omar supervisor) indistinguishable; page itself
   warns any local user can open screen. No login/staff picker per action.
2. CLI actor forgeable free text: --actor "totally-fake-person" accepted and
   recorded; --actor "screen" impersonates screen actions. No check actor is
   a real staff member.
3. Clinic choices change unaudited: eligibility_base_cents 180000 -> 1 saved
   via screen, zero audit rows for it (5 rows total, none choices). Backup
   also no audit row. Eligibility policy can change with no who/when record.
4. No before/after: person.update detail="Mona Khalil" only; income
   210000 -> 999999 not in audit. Cannot reconstruct what changed.
5. Restore erases audit history: 5 audit rows -> 1 row transfer.import
   detail="rows=3" actor=screen. Prior who/when gone, no backup file name,
   no record of pre-restore state in audit itself.
6. When is raw UTC seconds: created_at "...T07:24:44+00:00" for all 5 screen
   actions same second; audit-list shows UTC, no clinic timezone conversion.
7. No audit view on screen (page has no audit/تدقيق); audit-list CLI only,
   entity filter only, limit capped 1000, no actor/action/date search.
8. No tamper evidence: audit_log rows can be deleted/updated by anyone with
   DB file access, no hash chain/signature to detect it in audit-list.

Unmeasured: real browser = ? full test = ? (prohibited until defects closed)
