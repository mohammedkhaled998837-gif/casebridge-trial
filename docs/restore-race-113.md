# Breaker restore vs edit race + backup versions (task-113)

Base main d3f7d41. Errors only, no fix/merge/full test. Probe: Screen.handle
threads + live HTTP 127.0.0.1:8891, different data, hand totals.

Held: seed persons 2 income 111000+222000=333000 hand matched; backup v1,
edit income to 999000 (total 1221000), backup v2; restore v1 by name ->
(2,333000), restore latest -> (2,1221000). Corrupt/missing/traversal
backup_name rejected, live unchanged (2,333000). Writes serialize on
screen.lock in one process. Versioned backups never overwritten by name
(same-second counter -2 exists), 0600.

Defects:
1. **Restore breaks the screen for other threads.** /restore reopens live
   as `Store(live)` (screen.py ~859) with default check_same_thread=True,
   unlike Screen.__init__ check_same_thread=False. The restored connection
   is bound to the restore request thread; page() summary on any other
   HTTP thread raises sqlite3.ProgrammingError uncaught in do_GET ->
   RemoteDisconnected, no response. Live HTTP: 3 concurrent GETs after
   restore crashed this way; concurrent backup/restore/edit workers died
   fetching the token. Direct handle() threads: 30/30 race calls and
   20/20 two-restore calls ProgrammingError. A lucky same-thread reuse
   masks it in single-tab clicking.
2. **Kept pre-restore copy overwritten from the 3rd restore.** keep name
   only before-restore.db then before-restore-2.db; if -2 exists,
   live.replace(keep) overwrites it. Measured kept (3,1222000) ->
   overwritten by (3,335000) -> overwritten by (3,336000): earlier kept
   live states silently lost, despite "previous kept / nothing deleted".
3. **Backup versions undiscoverable.** Page lists neither v1 nor v2 name;
   restore form is free text placeholder only. User cannot pick an older
   version from the screen unless they memorised the timestamp filename.
4. **backup.json pointer 0660** (write_bytes default) while versioned
   backups and live.db are 0600: latest client-data copy group-readable.
   Pointer write is also non-atomic (truncate+write in place).
5. **Second screen process on same db after restore:** its edit fails raw
   English `OperationalError attempt to write a readonly database`, no
   plain message/reload guidance; its page still shows pre-restore state.
6. Corrupt-restore attempts leave restored.db + restored-previous.db
   scratch copies (3.9MB each, 0600) beside live, never cleaned/named to
   user. Traversal backup_name error shows wrong Arabic field example
   (person name example for a file name).

Unmeasured: real browser two tabs = ?; full test = ? (forbidden until
defects closed); merge = ? sole merger.
