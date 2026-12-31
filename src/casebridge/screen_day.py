"""Clinic screen topic: day."""

import os
import secrets
from pathlib import Path
from typing import Any

from . import attention, csv_import, helpers, national, reports, transfer
from .errors import CasebridgeError
from .screen_common import _backup_name, _clinic_currency
from .store import Store


def page_end_day(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    backup_options = ctx["backup_options"]
    return f"""<h2 id="end-day">6. End of day</h2>
<form method="post" action="/end-day"><input type="hidden" name="token" value="{token}">
<label>Today's date <input name="today" placeholder="2026-01-06"
required></label>

<label>Country (choose yours, none is assumed) 
<input name="country" placeholder="Optional country name">
</label>
<label><input type="checkbox" name="masked_export" value="yes">
Masked export for sharing (hides name, contact and income)</label>
<button>Summary, attention list and export people</button></form>
<form method="post" action="/backup"><input type="hidden" name="token" value="{token}">
<button>Backup</button></form>
<form method="post" action="/restore"><input type="hidden" name="token" value="{token}">

<label>Type yes to confirm: restore replaces the live database (old one is kept) 
<input name="confirm" required>
</label>
<label>Choose backup
<select name="backup_name">{backup_options}</select></label>
<button>Restore into live database</button></form>
"""


def page_tail(screen: Any, ctx: dict[str, Any]) -> str:
    return """<script>function showBusy(){document.getElementById('busy').hidden=false;
document.getElementById('busy-note').hidden=false;}</script>
</html>"""


def handle_day(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/end-day":
        country = national.lookup(form.get("country", ""))
        summary = reports.summary(screen.store, today=form["today"])
        attn = attention.attention_report(
            screen.store, as_of=form["today"], choices=screen.choices(), country=country
        )
        masked = form.get("masked_export") == "yes"
        export_path = Path(screen.store.path).with_name(
            "persons-masked.csv" if masked else "persons-out.csv"
        )
        exported = csv_import.write_csv_export(
            screen.store, "persons", export_path, masked=masked, currency=_clinic_currency(screen)
        )
        return (
            f"matters={summary['matters_by_status']} attention={attn['counts']} "
            f"persons_rows={exported['rows']} omitted_limits={attn.get('omitted_limits', [])}"
        )
    if path == "/backup":
        # Versioned file every time; earlier backups are never
        # silently overwritten. backup.json stays the latest pointer.
        from datetime import datetime

        live = Path(screen.store.path)
        if live.with_name("backup.json").is_symlink():
            raise CasebridgeError("refusing backup: backup.json is a symlink; remove it first")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        versioned = live.with_name(f"backup-{stamp}.json")
        counter = 2
        while versioned.exists():
            versioned = live.with_name(f"backup-{stamp}-{counter}.json")
            counter += 1
        result = transfer.write_export(screen.store, versioned)
        pointer_tmp = live.with_name(f"backup.json.tmp-{secrets.token_hex(4)}")
        fd = helpers.open_private_file(pointer_tmp, exclusive=True)
        with os.fdopen(fd, "wb") as handle:
            handle.write(versioned.read_bytes())
        pointer_tmp.replace(live.with_name("backup.json"))
        os.chmod(live.with_name("backup.json"), 0o600)
        with screen.store.write() as conn:
            helpers.audit(
                conn,
                actor,
                "backup.create",
                "backup",
                0,
                f"file={versioned.name} counts={result['counts']}",
            )
        return f"backup file={versioned.name} counts={result['counts']}"
    if path == "/restore":
        if form.get("confirm") != "yes":
            raise CasebridgeError("restore replaces the live database; type confirm=yes to confirm")
        live = Path(screen.store.path)
        restored_path = live.with_name(f"restored-{secrets.token_hex(6)}.db")
        restored = Store(restored_path, check_same_thread=False)
        try:
            result = transfer.import_bundle(
                restored,
                actor,
                transfer.read_import_file(
                    live.with_name(_backup_name(form.get("backup_name", "")))
                ),
            )
        except BaseException:
            restored.close()
            # Clean only our own scratch copies; live untouched.
            for suffix in ("", "-wal", "-shm", "-journal"):
                Path(str(restored_path) + suffix).unlink(missing_ok=True)
            raise
        restored.close()
        # Verified in a scratch db first; only then swap live,
        # keeping every old live file under a fresh name. Audit
        # history is preserved across the swap, with a marker.
        backup_name = _backup_name(form.get("backup_name", ""))
        old_audit = [
            dict(r)
            for r in screen.store.conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
        ]
        screen.store.close()
        keep = live.with_name("before-restore.db")
        counter = 2
        while keep.exists():
            keep = live.with_name(f"before-restore-{counter}.db")
            counter += 1
        live.replace(keep)
        restored_path.replace(live)
        os.chmod(live, 0o600)
        screen.store = Store(live, check_same_thread=False)
        with screen.store.write() as conn:
            conn.execute("DELETE FROM audit_log")
            for row in old_audit:
                conn.execute(
                    "INSERT INTO audit_log (id, actor, action, entity,"
                    " entity_id, detail, created_at, prev_hash, entry_hash)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        row["id"],
                        row["actor"],
                        row["action"],
                        row["entity"],
                        row["entity_id"],
                        row["detail"],
                        row["created_at"],
                        row.get("prev_hash", ""),
                        row.get("entry_hash", ""),
                    ),
                )
            helpers.audit(
                conn,
                actor,
                "restore.preserve",
                "backup",
                0,
                f"backup={backup_name} total_rows={result['total_rows']} "
                f"previous_kept={keep.name} "
                f"audit_preserved={len(old_audit)}",
            )
        return (
            f"restored live database total_rows={result['total_rows']} "
            f"previous kept as {keep.name} "
            f"audit_preserved={len(old_audit)}"
        )

    return None
