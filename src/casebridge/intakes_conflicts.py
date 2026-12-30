"""Conflict checks (split from intakes)."""

from . import helpers, validation
from .entries import Conn, Record, Row

INTAKE_OPEN_STATUSES = ("new", "screening", "conflict_pending")

# A closed-matter opponent is a warning for a human to judge, recorded
# in the conflict note; it does not block acceptance by itself. Every
# other conflict kind blocks until a supervisor overrides with a reason.
CONFLICT_WARNING_KINDS = frozenset({"adverse_party_is_former_client", "near_name_former_client"})


def _blocking_hits(hits: list[Record]) -> list[Record]:
    return [hit for hit in hits if hit["kind"] not in CONFLICT_WARNING_KINDS]


def _conflict_state(hits: list[Record]) -> tuple[str, str]:
    """(conflict_status, intake_status) for a set of conflict hits."""
    if _blocking_hits(hits):
        return "hit", "conflict_pending"
    if hits:
        return "warning", "screening"
    return "clear", "screening"


def _fold_name(value: str) -> str:
    """Extra folding for near-name warnings: Arabic ي/ى, ة/ه, على/علي,
    hamza forms, and Latin spelling variants via token comparison."""
    folded = validation.normalize_name(value)
    folded = (
        folded.replace("ى", "ي")
        .replace("ة", "ه")
        .replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ؤ", "و")
        .replace("ئ", "ي")
    )
    return folded


def _near_name(a: str, b: str) -> bool:
    """True when two names are close enough a human must judge:
    same folded tokens in any order, one name inside the other,
    a middle initial, or a one-letter spelling variant per token."""
    ta = [t for t in _fold_name(a).split() if len(t) > 1]
    tb = [t for t in _fold_name(b).split() if len(t) > 1]
    if not ta or not tb:
        return False
    if set(ta) == set(tb):
        return True
    if set(ta) <= set(tb) or set(tb) <= set(ta):
        return True
    if len(ta) != len(tb):
        return False

    def close(x: str, y: str) -> bool:
        if x == y:
            return True
        if abs(len(x) - len(y)) > 1:
            return False
        # one substitution / insertion / deletion
        if len(x) == len(y):
            return sum(1 for c, d in zip(x, y, strict=True) if c != d) <= 1
        short, long_ = sorted((x, y), key=len)
        return any(long_[:i] + long_[i + 1 :] == short for i in range(len(long_)))

    return all(close(x, y) for x, y in zip(sorted(ta), sorted(tb), strict=True))


def _conflict_hits(conn: Conn, intake: Row) -> list[Record]:
    """Exact hits plus near-name warnings a human must review.

    Directions: adverse party is a current client (hit), former
    client (warning), pending applicant (warning), the applicant
    themself or a staff member (warning); applicant named adverse
    on an accepted intake (hit) or a pending intake (warning).
    Every hit carries disambiguation details (contact, language,
    matter title/status) so same-name people can be told apart.
    """
    hits: list[Record] = []
    person = helpers.get_row(conn, "persons", intake["person_id"])
    adverse = conn.execute(
        "SELECT full_name FROM adverse_parties WHERE intake_id = ?", (intake["id"],)
    ).fetchall()
    clients = conn.execute(
        "SELECT p.id, p.full_name, p.contact, p.language,"
        " m.title AS matter_title, m.status AS matter_status,"
        " m.issue_area FROM persons p"
        " JOIN matters m ON m.person_id = p.id WHERE p.id != ?",
        (intake["person_id"],),
    ).fetchall()
    pending = conn.execute(
        "SELECT p.id, p.full_name, p.contact, p.language, i.id AS intake_id"
        " FROM persons p JOIN intakes i ON i.person_id = p.id"
        " WHERE i.id != ? AND i.status IN ('new','screening','conflict_pending')"
        " AND p.id != ?",
        (intake["id"], intake["person_id"]),
    ).fetchall()
    staff = conn.execute("SELECT id, name, role FROM staff WHERE active = 1").fetchall()
    for party in adverse:
        name = party["full_name"]
        if _fold_name(name) == _fold_name(person["full_name"]) or _near_name(
            name, person["full_name"]
        ):
            hits.append(
                {
                    "kind": "adverse_party_is_self",
                    "name": name,
                    "matched_person_id": person["id"],
                    "contact": person["contact"],
                    "language": person["language"],
                }
            )
        for member in staff:
            if _near_name(name, member["name"]):
                hits.append(
                    {
                        "kind": "adverse_party_is_staff",
                        "name": name,
                        "matched_staff_id": member["id"],
                        "matched_name": member["name"],
                        "role": member["role"],
                    }
                )
        for row in clients:
            exact = _fold_name(name) == _fold_name(row["full_name"])
            if exact or _near_name(name, row["full_name"]):
                former = row["matter_status"] == "closed"
                kind = (
                    "adverse_party_is_former_client"
                    if former and exact
                    else "near_name_former_client"
                    if former
                    else "adverse_party_is_client"
                    if exact
                    else "near_name_warning"
                )
                hits.append(
                    {
                        "kind": kind,
                        "name": name,
                        "matched_person_id": row["id"],
                        "matched_name": row["full_name"],
                        "contact": row["contact"],
                        "language": row["language"],
                        "matter_title": row["matter_title"],
                        "matter_status": row["matter_status"],
                        "issue_area": row["issue_area"],
                    }
                )
        for row in pending:
            if _near_name(name, row["full_name"]):
                hits.append(
                    {
                        "kind": "adverse_party_is_pending_applicant",
                        "name": name,
                        "matched_person_id": row["id"],
                        "matched_name": row["full_name"],
                        "matched_intake_id": row["intake_id"],
                        "contact": row["contact"],
                        "language": row["language"],
                    }
                )
    # Reverse direction: the applicant named as an opponent elsewhere.
    # An opponent of any still-open matter counts even when that
    # matter's intake status no longer says accepted (recorded before
    # decline-after-acceptance was refused, or restored from such a
    # copy), so the matter itself is checked, not only the intake.
    rows = conn.execute(
        "SELECT ap.intake_id, ap.full_name, i.status,"
        " EXISTS (SELECT 1 FROM matters m WHERE m.intake_id = i.id"
        " AND m.status IN ('open','on_hold')) AS matter_open"
        " FROM adverse_parties ap"
        " JOIN intakes i ON i.id = ap.intake_id"
        " WHERE ap.intake_id != ? AND (i.status IN"
        " ('accepted','new','screening','conflict_pending')"
        " OR EXISTS (SELECT 1 FROM matters m WHERE m.intake_id = i.id"
        " AND m.status IN ('open','on_hold')))",
        (intake["id"],),
    ).fetchall()
    for row in rows:
        if _near_name(person["full_name"], row["full_name"]):
            hits.append(
                {
                    "kind": (
                        "applicant_is_adverse_elsewhere"
                        if row["status"] == "accepted" or row["matter_open"]
                        else "applicant_is_adverse_on_pending"
                    ),
                    "name": person["full_name"],
                    "matched_intake_id": row["intake_id"],
                    "matched_name": row["full_name"],
                    "contact": person["contact"],
                    "language": person["language"],
                }
            )
    # De-duplicate identical kind+match.
    seen: set[tuple[object, ...]] = set()
    unique = []
    for hit in hits:
        key = (
            hit["kind"],
            hit.get("matched_person_id"),
            hit.get("matched_intake_id"),
            hit.get("matched_staff_id"),
        )
        if key not in seen:
            seen.add(key)
            unique.append(hit)
    return unique
