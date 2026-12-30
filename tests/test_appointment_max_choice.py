import pytest
from conftest import ACTOR, make_matter

from casebridge import scheduling
from casebridge.cli import main
from casebridge.errors import ValidationError


def _book(clinic, person, matter, **overrides):
    kwargs = dict(
        person_id=person["id"],
        staff_id=clinic["attorney"]["id"],
        starts_at="2026-01-12T10:00:00+00:00",
        ends_at="2026-01-12T13:00:00+00:00",  # 3 hours by hand
        purpose="Long advice session",
        matter_id=matter["id"],
    )
    kwargs.update(overrides)
    return scheduling.book_appointment(clinic["store"], ACTOR, **kwargs)


def test_appointment_max_is_clinic_choice(clinic):
    person, _, matter = make_matter(clinic)
    # No clinic limit: refused naming the field, never the invented 12.
    with pytest.raises((TypeError, ValidationError), match="max_appointment_hours"):
        _book(clinic, person, matter)
    # Clinic limit 2 refuses the 3-hour booking naming its own limit.
    with pytest.raises(ValidationError, match="max_appointment_hours=2"):
        _book(clinic, person, matter, max_appointment_hours=2)
    # Clinic limit 3 accepts exactly 3 hours.
    booked = _book(clinic, person, matter, max_appointment_hours=3)
    assert booked["status"] == "scheduled"
    # Bad limits refused naming the field.
    for bad in (0, -1, True, "3"):
        with pytest.raises(ValidationError, match="max_appointment_hours"):
            _book(clinic, person, matter, max_appointment_hours=bad)


def test_appointment_book_cli_requires_and_accepts_limit(clinic, capsys):
    person, _, matter = make_matter(clinic)
    db = str(clinic["store"].path)
    base = [
        "--db",
        db,
        "--actor",
        "Ana Ruiz",
        "appointment-book",
        "--person-id",
        str(person["id"]),
        "--staff-id",
        str(clinic["attorney"]["id"]),
        "--matter-id",
        str(matter["id"]),
        "--starts-at",
        "2026-01-12T10:00:00+00:00",
        "--ends-at",
        "2026-01-12T13:00:00+00:00",
        "--purpose",
        "Long advice session",
    ]
    with pytest.raises(SystemExit) as excinfo:
        main(base)
    assert excinfo.value.code == 2
    assert "--max-appointment-hours" in capsys.readouterr().err
    code = main([*base, "--max-appointment-hours", "3"])
    assert code == 0
    assert "status=scheduled" in capsys.readouterr().out
