import pytest
from conftest import ACTOR, CHOICES, make_matter, make_person

from casebridge import intakes
from casebridge.errors import ConflictError, RuleError, StateError, ValidationError
from casebridge.validation import normalize_name


def test_eligibility_bands_at_boundaries():
    # Test clinic choices: household of 1 limit 180_000; borderline ceiling 225_000.
    assert intakes.eligibility_band(1, 180_000, CHOICES)["band"] == "within"
    assert intakes.eligibility_band(1, 180_001, CHOICES)["band"] == "borderline"
    assert intakes.eligibility_band(1, 225_000, CHOICES)["band"] == "borderline"
    assert intakes.eligibility_band(1, 225_001, CHOICES)["band"] == "over"
    # Household of 3 adds two per-person increments.
    assert intakes.eligibility_band(3, 310_000, CHOICES)["limit_cents"] == 310_000
    assert intakes.eligibility_band(3, 310_000, CHOICES)["band"] == "within"


def test_normalize_name_folds_accents_case_and_punctuation():
    assert normalize_name("María  O'Neil") == normalize_name("maria oneil")
    assert normalize_name("  Ana-Maria   Ruiz ") == "ana maria ruiz"


def test_blank_actor_is_unusable_input(store):
    with pytest.raises(ValidationError) as exc:
        intakes.add_staff(store, "  ", name="X", role="attorney", languages="en", capacity=20)
    assert exc.value.exit_code == 2
    assert exc.value.code == "validation_error"


def test_invalid_role_and_language_rejected(store):
    with pytest.raises(ValidationError):
        intakes.add_staff(store, ACTOR, name="X", role="judge", languages="en", capacity=20)
    with pytest.raises(ValidationError):
        make_person(store, language="english")
    with pytest.raises(ValidationError):
        make_person(store, income=-1)
    with pytest.raises(ValidationError):
        make_person(store, household=0)


def test_screen_then_accept_opens_matter_with_checklist(clinic):
    store = clinic["store"]
    person, intake, matter = make_matter(clinic)
    assert matter["status"] == "open"
    assert matter["person_name"] == "Sam Lee"
    assert [d["name"] for d in matter["documents"]] == [
        "Photo identification",
        "Lease or occupancy agreement",
        "Rent payment records",
        "Notices received",
    ]
    assert all(d["status"] == "needed" for d in matter["documents"])
    assert intakes.get_intake(store, intake["id"])["status"] == "accepted"


def test_accept_before_screening_refused(clinic):
    store = clinic["store"]
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="family",
        summary="Custody paperwork",
        received_on="2026-01-05",
    )
    with pytest.raises(StateError):
        intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-01-06")


def test_conflict_when_adverse_party_is_existing_client(clinic):
    store = clinic["store"]
    make_matter(clinic, name="María O'Neil")
    applicant = make_person(store, name="Other Person")
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=applicant["id"],
        issue_area="housing",
        summary="Dispute with neighbour",
        received_on="2026-01-07",
        adverse_parties=["maria oneil"],
    )
    screened = intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["conflict_status"] == "hit"
    assert screened["status"] == "conflict_pending"
    assert screened["conflict_hits"][0]["kind"] == "adverse_party_is_client"
    with pytest.raises(ConflictError):
        intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-01-08")
    # A supervisor override with a reason unblocks, and is audited.
    matter = intakes.accept_intake(
        store,
        ACTOR,
        intake["id"],
        title="T",
        opened_on="2026-01-08",
        override_reason="Different household; supervisor reviewed",
        supervisor_id=clinic["supervisor"]["id"],
    )
    assert matter["status"] == "open"


def test_conflict_when_applicant_is_adverse_on_accepted_intake(clinic):
    store = clinic["store"]
    make_matter(clinic, name="First Client", adverse=["Harbor Properties"])
    applicant = make_person(store, name="Harbor Properties")
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=applicant["id"],
        issue_area="consumer",
        summary="Billing dispute",
        received_on="2026-01-09",
    )
    screened = intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["conflict_hits"][0]["kind"] == "applicant_is_adverse_elsewhere"


def test_override_requires_real_supervisor(clinic):
    store = clinic["store"]
    rich = make_person(store, name="High Income", household=1, income=900_000)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=rich["id"],
        issue_area="benefits",
        summary="Appeal",
        received_on="2026-01-05",
    )
    screened = intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["eligibility"] == "over"
    with pytest.raises(ConflictError):
        intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-01-06")
    with pytest.raises(RuleError):
        intakes.accept_intake(
            store,
            ACTOR,
            intake["id"],
            title="T",
            opened_on="2026-01-06",
            override_reason="Pro bono exception",
            supervisor_id=clinic["attorney"]["id"],
        )  # attorney is not a supervisor
    matter = intakes.accept_intake(
        store,
        ACTOR,
        intake["id"],
        title="T",
        opened_on="2026-01-06",
        override_reason="Pro bono exception",
        supervisor_id=clinic["supervisor"]["id"],
    )
    assert matter["status"] == "open"


def test_accepted_intake_with_open_matter_cannot_be_declined(clinic):
    store = clinic["store"]
    _person, intake, matter = make_matter(
        clinic, name="First Client", adverse=["Harbor Properties"]
    )
    assert matter["status"] == "open"
    with pytest.raises(StateError, match="accepted"):
        intakes.decline_intake(store, ACTOR, intake["id"], reason="Changed mind")
    assert intakes.get_intake(store, intake["id"])["status"] == "accepted"
    # The opponent of the still-open matter must stay visible to the
    # reverse conflict check when they apply themselves.
    applicant = make_person(store, name="Harbor Properties")
    later = intakes.add_intake(
        store,
        ACTOR,
        person_id=applicant["id"],
        issue_area="consumer",
        summary="Billing dispute",
        received_on="2026-01-09",
    )
    screened = intakes.screen_intake(
        store, ACTOR, later["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["conflict_status"] == "hit"
    assert any(hit["kind"] == "applicant_is_adverse_elsewhere" for hit in screened["conflict_hits"])


def test_reverse_check_sees_opponent_of_open_matter_even_if_intake_declined(clinic):
    # Data recorded before decline-after-acceptance was refused (or
    # restored from such a copy) can hold a declined intake whose
    # matter is still open; its opponent must not vanish from screening.
    store = clinic["store"]
    _person, intake, matter = make_matter(
        clinic, name="First Client", adverse=["Harbor Properties"]
    )
    assert matter["status"] == "open"
    with store.write() as conn:
        conn.execute("UPDATE intakes SET status = 'declined' WHERE id = ?", (intake["id"],))
    applicant = make_person(store, name="Harbor Properties")
    later = intakes.add_intake(
        store,
        ACTOR,
        person_id=applicant["id"],
        issue_area="consumer",
        summary="Billing dispute",
        received_on="2026-01-09",
    )
    screened = intakes.screen_intake(
        store, ACTOR, later["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["conflict_status"] == "hit"
    assert any(hit["kind"] == "applicant_is_adverse_elsewhere" for hit in screened["conflict_hits"])


def test_decline_requires_open_intake_and_reason(clinic):
    store = clinic["store"]
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="other",
        summary="Outside scope",
        received_on="2026-01-05",
    )
    declined = intakes.decline_intake(store, ACTOR, intake["id"], reason="Outside scope")
    assert declined["status"] == "declined"
    with pytest.raises(StateError):
        intakes.decline_intake(store, ACTOR, intake["id"], reason="Again")


def test_capacity_and_role_gate_lead_assignment(clinic):
    store = clinic["store"]
    make_matter(clinic, name="Client One")
    make_matter(clinic, name="Client Two")
    # Attorney capacity is 2; the third matter cannot be led by them.
    person = make_person(store, name="Client Three")
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="family",
        summary="Help",
        received_on="2026-01-05",
    )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    with pytest.raises(RuleError, match="at capacity"):
        intakes.accept_intake(
            store,
            ACTOR,
            intake["id"],
            title="T",
            opened_on="2026-01-06",
            lead_staff_id=clinic["attorney"]["id"],
        )
    # Intake workers cannot lead matters at all.
    worker = intakes.add_staff(
        store, ACTOR, name="Ivy", role="intake_worker", languages="en", capacity=20
    )
    with pytest.raises(RuleError, match="cannot lead"):
        intakes.accept_intake(
            store,
            ACTOR,
            intake["id"],
            title="T",
            opened_on="2026-01-06",
            lead_staff_id=worker["id"],
        )


def test_deactivate_staff_with_open_matters_refused(clinic):
    make_matter(clinic)
    with pytest.raises(RuleError, match="still leads"):
        intakes.deactivate_staff(clinic["store"], ACTOR, clinic["attorney"]["id"])


def test_arabic_names_conflict_only_when_the_same(clinic):
    store = clinic["store"]
    assert normalize_name("منى علي") != normalize_name("يوسف نبيل")
    assert normalize_name("منى  علي") == normalize_name("منى علي")
    mona = make_person(store, name="منى علي")
    first = intakes.add_intake(
        store,
        ACTOR,
        person_id=mona["id"],
        issue_area="housing",
        summary="Eviction",
        received_on="2026-01-05",
    )
    intakes.screen_intake(
        store, ACTOR, first["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    intakes.accept_intake(
        store,
        ACTOR,
        first["id"],
        title="Mona housing",
        opened_on="2026-01-06",
        lead_staff_id=clinic["attorney"]["id"],
    )
    youssef = make_person(store, name="يوسف نبيل")
    other = intakes.add_intake(
        store,
        ACTOR,
        person_id=youssef["id"],
        issue_area="benefits",
        summary="Payment stopped",
        received_on="2026-01-05",
        adverse_parties=["شركة الأفق"],
    )
    screened = intakes.screen_intake(
        store, ACTOR, other["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["conflict_status"] == "clear"
    same = intakes.add_intake(
        store,
        ACTOR,
        person_id=youssef["id"],
        issue_area="housing",
        summary="Landlord dispute",
        received_on="2026-01-05",
        adverse_parties=["منى علي"],
    )
    screened = intakes.screen_intake(
        store, ACTOR, same["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["conflict_status"] == "hit"


def _screened_intake(clinic, person, adverse=(), received_on="2026-01-05"):
    store = clinic["store"]
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Needs help",
        received_on=received_on,
        adverse_parties=list(adverse),
    )
    screened = intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    return intake, screened


def test_accept_recheck_block_persists_conflict_warning(clinic):
    """Adverse becomes a client after screening: accept blocks and the
    pending warning survives the blocked transaction."""
    store = clinic["store"]
    applicant = make_person(store, name="Applicant One")
    intake, screened = _screened_intake(clinic, applicant, adverse=["Landlord Larry"])
    assert screened["conflict_status"] == "clear"
    larry = make_person(store, name="Landlord Larry")
    larry_intake, _ = _screened_intake(clinic, larry, received_on="2026-01-06")
    intakes.accept_intake(
        store,
        ACTOR,
        larry_intake["id"],
        title="Larry matter",
        opened_on="2026-01-07",
        override_reason="pending adverse reviewed",
        supervisor_id=clinic["supervisor"]["id"],
    )
    with pytest.raises(ConflictError, match="conflict"):
        intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-01-08")
    after = intakes.get_intake(store, intake["id"])
    assert after["status"] == "conflict_pending"
    assert after["conflict_status"] == "hit"
    assert "adverse_party_is_client" in after["conflict_note"]


def test_closed_opponent_is_human_warning_not_blocker(clinic):
    """Adverse party whose matter is closed: warning for a human to
    judge, recorded in the note, but acceptance is not blocked."""
    from casebridge import matters

    store = clinic["store"]
    _person, _intake, matter = make_matter(clinic, name="Former Client")
    matters.close_matter(
        store, ACTOR, matter["id"], closed_on="2026-02-01", reason="done", force_reason="settled"
    )
    applicant = make_person(store, name="Applicant Two")
    intake, screened = _screened_intake(
        clinic, applicant, adverse=["Former Client"], received_on="2026-02-02"
    )
    assert screened["conflict_status"] == "warning"
    assert screened["status"] == "screening"
    assert "adverse_party_is_former_client" in screened["conflict_note"]
    opened = intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-02-03")
    assert opened["status"] == "open"


def test_person_edit_invalidates_screening(clinic):
    """Income/name edits after screening reset the intake so stale
    eligibility/conflict results cannot be accepted."""
    store = clinic["store"]
    person = make_person(store, name="Rich Later", income=100_000)
    intake, screened = _screened_intake(clinic, person)
    assert screened["eligibility"] == "within"
    intakes.update_person(store, ACTOR, person["id"], monthly_income_cents=9_000_000)
    after = intakes.get_intake(store, intake["id"])
    assert after["status"] == "new"
    assert after["eligibility"] == "unassessed"
    assert after["conflict_status"] == "unchecked"
    with pytest.raises(StateError, match="screen it before accepting"):
        intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-01-08")


def test_name_edit_rechecks_accepted_open_matter_both_directions(clinic, desk_on):
    """Renaming an accepted client with an open matter rechecks in
    both directions in the same operation: their own intake (now
    named adverse on another accepted intake) and that other intake
    (its opponent is now a current client). Both stay accepted with
    a conflict hit, so the attention report alerts a supervisor;
    renaming back clears both hits again."""
    from casebridge import attention

    desk_on("2026-01-09")
    store = clinic["store"]
    _amina, amina_intake, _amina_matter = make_matter(
        clinic, name="Amina Client", adverse=["Omar Haddad"]
    )
    omar, omar_intake, omar_matter = make_matter(clinic, name="Omar Farouk")
    assert omar_matter["status"] == "open"
    for intake in (amina_intake, omar_intake):
        before = intakes.get_intake(store, intake["id"])
        assert before["status"] == "accepted"
        assert before["conflict_status"] == "clear"

    intakes.update_person(store, ACTOR, omar["id"], full_name="Omar Haddad")

    own = intakes.get_intake(store, omar_intake["id"])
    assert own["status"] == "accepted"
    assert own["conflict_status"] == "hit"
    assert "applicant_is_adverse_elsewhere" in own["conflict_note"]
    other = intakes.get_intake(store, amina_intake["id"])
    assert other["status"] == "accepted"
    assert other["conflict_status"] == "hit"
    assert "adverse_party_is_client" in other["conflict_note"]
    report = attention.attention_report(store, as_of="2026-01-09", choices=CHOICES)
    alerts = {i["entity_id"]: i for i in report["items"] if i["area"] == "intakes"}
    assert set(alerts) == {amina_intake["id"], omar_intake["id"]}
    assert all("supervisor" in alert["message"] for alert in alerts.values())
    rechecked = {
        row[0]
        for row in store.conn.execute(
            "SELECT entity_id FROM audit_log WHERE action = 'intake.conflict_recheck'"
        ).fetchall()
    }
    assert rechecked == {amina_intake["id"], omar_intake["id"]}

    intakes.update_person(store, ACTOR, omar["id"], full_name="Omar Farouk")

    for intake in (amina_intake, omar_intake):
        cleared = intakes.get_intake(store, intake["id"])
        assert cleared["status"] == "accepted"
        assert cleared["conflict_status"] == "clear"
        assert cleared["conflict_note"] == ""
    report = attention.attention_report(store, as_of="2026-01-09", choices=CHOICES)
    assert not [i for i in report["items"] if i["area"] == "intakes"]


def test_accept_recheck_and_block_are_one_transaction(clinic, monkeypatch):
    """Recheck, persistence and the block are one transaction: a
    single conflict read inside BEGIN IMMEDIATE, so no writer can
    turn the opponent into a client between read and decision, and
    the pending warning commits before the refusal is raised."""
    store = clinic["store"]
    applicant = make_person(store, name="Applicant Race")
    intake, screened = _screened_intake(clinic, applicant, adverse=["Landlord Sami"])
    assert screened["conflict_status"] == "clear"
    sami = make_person(store, name="Landlord Sami")
    sami_intake, _ = _screened_intake(clinic, sami, received_on="2026-01-06")
    intakes.accept_intake(
        store,
        ACTOR,
        sami_intake["id"],
        title="Sami matter",
        opened_on="2026-01-07",
        override_reason="pending adverse reviewed",
        supervisor_id=clinic["supervisor"]["id"],
    )
    real_hits = intakes._conflict_hits
    calls = {"n": 0}

    def counting_hits(conn, intake_row):
        calls["n"] += 1
        # A second writer cannot register anyone mid-accept: the
        # accept transaction already holds the write lock.
        from casebridge.store import Store

        other = Store(store.path, busy_timeout_ms=0)
        try:
            with pytest.raises(ValidationError, match="locked"):
                make_person(other, name="Late Opponent")
        finally:
            other.close()
        return real_hits(conn, intake_row)

    monkeypatch.setattr(intakes, "_conflict_hits", counting_hits)
    with pytest.raises(ConflictError, match="conflict"):
        intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-01-08")
    after = intakes.get_intake(store, intake["id"])
    assert calls["n"] == 1
    assert after["status"] == "conflict_pending"
    assert after["conflict_status"] == "hit"
    assert "adverse_party_is_client" in after["conflict_note"]


def test_closed_opponent_near_name_is_human_warning(clinic):
    """A one-letter spelling of a closed-matter opponent is the same
    human-decides warning as the exact name, not a blocker."""
    from casebridge import matters

    store = clinic["store"]
    _person, _intake, matter = make_matter(clinic, name="Former Farouk")
    matters.close_matter(
        store, ACTOR, matter["id"], closed_on="2026-02-01", reason="done", force_reason="settled"
    )
    applicant = make_person(store, name="Applicant Near")
    intake, screened = _screened_intake(
        clinic, applicant, adverse=["Former Farouq"], received_on="2026-02-02"
    )
    assert screened["conflict_status"] == "warning"
    assert screened["status"] == "screening"
    assert "former" in screened["conflict_note"]
    opened = intakes.accept_intake(store, ACTOR, intake["id"], title="T", opened_on="2026-02-03")
    assert opened["status"] == "open"


def test_accept_invalid_supervisor_or_lead_keeps_pending_warning(clinic):
    """Opponent became a client after screening; an accept refused for a
    nonexistent supervisor or lead must still leave the recorded
    conflict_pending warning, not roll back to screening/clear."""
    store = clinic["store"]
    for label, kwargs in (
        ("supervisor", {"override_reason": "reviewed", "supervisor_id": 999}),
        (
            "lead",
            {
                "override_reason": "reviewed",
                "supervisor_id": clinic["supervisor"]["id"],
                "lead_staff_id": 999,
            },
        ),
    ):
        applicant = make_person(store, name=f"Applicant {label}")
        intake, screened = _screened_intake(clinic, applicant, adverse=[f"Landlord {label}"])
        assert screened["conflict_status"] == "clear"
        opponent = make_person(store, name=f"Landlord {label}")
        opp_intake, _ = _screened_intake(clinic, opponent, received_on="2026-01-06")
        intakes.accept_intake(
            store,
            ACTOR,
            opp_intake["id"],
            title=f"{label} matter",
            opened_on="2026-01-07",
            override_reason="pending adverse reviewed",
            supervisor_id=clinic["supervisor"]["id"],
        )
        with pytest.raises(Exception, match="999|not found"):
            intakes.accept_intake(
                store, ACTOR, intake["id"], title="T", opened_on="2026-01-08", **kwargs
            )
        after = intakes.get_intake(store, intake["id"])
        assert after["status"] == "conflict_pending", label
        assert after["conflict_status"] == "hit", label
        assert "adverse_party_is_client" in after["conflict_note"], label


def test_add_opponent_after_screening_rechecks_and_alerts_supervisor(clinic, desk_on):
    """Opponent learned after a clear screening: adding them rechecks
    at once, a current-client hit moves the intake to
    conflict_pending, and the attention report alerts a supervisor."""
    from casebridge import attention

    desk_on("2026-01-09")
    store = clinic["store"]
    make_matter(clinic, name="Harbor Properties")
    applicant = make_person(store, name="Late Opponent Applicant")
    intake, screened = _screened_intake(clinic, applicant)
    assert screened["conflict_status"] == "clear"
    after = intakes.add_adverse_party(store, ACTOR, intake["id"], name="Harbor Properties")
    assert after["status"] == "conflict_pending"
    assert after["conflict_status"] == "hit"
    assert "adverse_party_is_client" in after["conflict_note"]
    assert after["adverse_parties"] == ["Harbor Properties"]
    report = attention.attention_report(store, as_of="2026-01-09", choices=CHOICES)
    alerts = [i for i in report["items"] if i["area"] == "intakes"]
    assert alerts and "supervisor" in alerts[0]["message"]
    assert alerts[0]["entity_id"] == intake["id"]
    with pytest.raises(RuleError, match="already"):
        intakes.add_adverse_party(store, ACTOR, intake["id"], name="harbor properties")


def test_add_opponent_before_screening_and_after_accept_alerts(clinic, desk_on):
    """Opponent learned after acceptance: recorded on the open matter's
    intake, rechecked, and alerted to a supervisor, never rejected
    into oblivion. A declined intake stays closed to opponents."""
    from casebridge import attention

    desk_on("2026-01-09")
    store = clinic["store"]
    make_matter(clinic, name="Existing Client")
    _person, intake, matter = make_matter(clinic, name="Accepted Applicant")
    after = intakes.add_adverse_party(store, ACTOR, intake["id"], name="Existing Client")
    assert after["status"] == "accepted"
    assert after["conflict_status"] == "hit"
    assert "adverse_party_is_client" in after["conflict_note"]
    assert after["adverse_parties"] == ["Existing Client"]
    report = attention.attention_report(store, as_of="2026-01-09", choices=CHOICES)
    alerts = [i for i in report["items"] if i["area"] == "intakes"]
    assert alerts and "supervisor" in alerts[0]["message"]
    assert alerts[0]["entity_id"] == intake["id"]
    assert matter["status"] == "open"
    declined_person = make_person(store, name="Declined Applicant")
    declined = intakes.add_intake(
        store,
        ACTOR,
        person_id=declined_person["id"],
        issue_area="housing",
        summary="Needs help",
        received_on="2026-01-09",
    )
    intakes.decline_intake(store, ACTOR, declined["id"], reason="out of scope")
    with pytest.raises(StateError, match="declined"):
        intakes.add_adverse_party(store, ACTOR, declined["id"], name="New Opponent")
    applicant = make_person(store, name="Fresh Applicant")
    fresh = intakes.add_intake(
        store,
        ACTOR,
        person_id=applicant["id"],
        issue_area="housing",
        summary="Needs help",
        received_on="2026-01-09",
    )
    after = intakes.add_adverse_party(store, ACTOR, fresh["id"], name="Some Landlord")
    assert after["status"] == "new"
    assert after["conflict_status"] == "unchecked"
    assert after["adverse_parties"] == ["Some Landlord"]


def test_person_update_and_adverse_add_commands(clinic, tmp_path, capsys):
    """CLI person-update uses the same update_person as the screen, so
    an income edit invalidates screening; intake-adverse-add rechecks."""
    from casebridge.cli import main

    store = clinic["store"]
    db = str(store.path)
    person = make_person(store, name="Command Person", income=100_000)
    intake, screened = _screened_intake(clinic, person)
    assert screened["eligibility"] == "within"
    assert (
        main(
            [
                "--db",
                db,
                "--actor",
                "Ana Ruiz",
                "person-update",
                str(person["id"]),
                "--monthly-income-cents",
                "90000",
            ]
        )
        == 0
    )
    capsys.readouterr()
    after = intakes.get_intake(store, intake["id"])
    assert after["status"] == "new"
    assert after["eligibility"] == "unassessed"
    assert (
        main(
            [
                "--db",
                db,
                "--actor",
                "Ana Ruiz",
                "intake-adverse-add",
                str(intake["id"]),
                "--name",
                "Command Opponent",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "Command Opponent" in out
