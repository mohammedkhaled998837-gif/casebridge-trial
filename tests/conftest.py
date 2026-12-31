import os
import shutil
import sqlite3
import stat
import threading
from pathlib import Path

import desk_day
import pytest

# Before the program or any test module is imported: every
# date.today()/datetime.now() reached during a test, in the tests
# and in the program's own default days, reads the one desk clock
# (tests/desk_day.py) instead of the machine calendar, so the
# suite passes on any day it is run.
desk_day.install()

from casebridge import intakes, settings, validation  # noqa: E402
from casebridge.store import Store, private_file_mode_decision  # noqa: E402

ACTOR = "coordinator"


@pytest.fixture(autouse=True)
def desk_clock(monkeypatch):
    """Stand every clock in the test on the desk day.

    The program's one today() starts from the desk day, the desk
    clock restarts at 09:00 for each test and keeps moving while
    it runs, and SQLite's own date('now') reads the same clock.
    """
    desk_day.reset_clock()
    monkeypatch.setattr(validation, "today", desk_day.today)
    real_connect = sqlite3.connect

    def connect(*args, factory=None, **kwargs):
        return real_connect(*args, factory=desk_day.desk_connection_class(factory), **kwargs)

    monkeypatch.setattr(sqlite3, "connect", connect)
    yield


def assert_private_file_mode(path):
    """Assert a private file's mode exactly, in the platform's terms.

    On POSIX the permission bits must be owner read/write only
    (0o600), asserted exactly and never loosened. Windows has no
    POSIX permission bits: ``st_mode`` there only reports the
    read-only flag (0o666 for a writable file, 0o444 for read-only)
    and access is governed by ACLs, so the exact observable
    equivalent of a private writable file is 0o666 -- a read-only
    0o444 still fails.
    """
    mode = stat.S_IMODE(os.stat(path).st_mode)
    # The same one decision health reporting asks; no second rule here.
    acceptable, note = private_file_mode_decision(mode)
    assert acceptable, note


# The test clinic's own published choices, entered explicitly like a
# real clinic's choices file; the program invents none of these.
CHOICES = settings.UserChoiceSettings(
    eligibility_base_cents=180_000,
    eligibility_per_person_cents=65_000,
    eligibility_borderline_percent=125,
    staff_capacity=20,
    receipt_threshold_cents=2500,
    supervisor_threshold_cents=50_000,
    small_cell_threshold=5,
    attention_within_days=14,
)


class TemplateDatabase:
    """The real current-schema database, built once per test session.

    Building the schema runs every migration; doing that for each test's
    new database dominated the suite. Each new database instead starts
    as a clean file copy of this template, built by the real Store code.
    """

    def __init__(self, path):
        self.path = path
        self._built = False
        self._lock = threading.Lock()

    def is_template_path(self, target):
        return os.path.abspath(target) == os.path.abspath(self.path)

    def copy_to(self, target):
        with self._lock:
            if target.exists():
                return
            if not self._built:
                Store(self.path).close()
                self._built = True
            # Another thread may have created the target while the
            # template was building; never overwrite a live database.
            if target.exists():
                return
            shutil.copyfile(self.path, target)
            os.chmod(target, 0o600)


@pytest.fixture(scope="session")
def template_database(tmp_path_factory):
    return TemplateDatabase(tmp_path_factory.mktemp("template-db") / "template.db")


@pytest.fixture(autouse=True)
def clean_database_copy(request, monkeypatch, template_database):
    """Start each new database from a clean template copy.

    Existing files are opened exactly as before, so upgrade, empty,
    corrupt and locked-database tests still exercise the real path.
    Tests marked scratch_db opt out entirely and build from scratch.
    """
    if request.node.get_closest_marker("scratch_db") is not None:
        yield
        return
    original_init = Store.__init__

    def init(self, path, *args, **kwargs):
        target = Path(path)
        if (
            not template_database.is_template_path(target)
            and str(path) != ":memory:"
            and target.parent.exists()
            and not target.exists()
        ):
            template_database.copy_to(target)
        original_init(self, path, *args, **kwargs)

    monkeypatch.setattr(Store, "__init__", init)
    yield


@pytest.fixture()
def store(tmp_path):
    db = Store(tmp_path / "clinic.db")
    yield db
    db.close()


@pytest.fixture()
def clinic(store):
    """A small seeded clinic: attorney, supervisor, interpreter."""
    attorney = intakes.add_staff(
        store, ACTOR, name="Ana Ruiz", role="attorney", languages="en,es", capacity=2
    )
    supervisor = intakes.add_staff(
        store, ACTOR, name="Sue Park", role="supervisor", languages="en", capacity=20
    )
    interpreter = intakes.add_interpreter(
        store, ACTOR, name="Marta Diaz", languages="es,pt", modes="in_person,phone"
    )
    return {
        "store": store,
        "attorney": attorney,
        "supervisor": supervisor,
        "interpreter": interpreter,
    }


def make_person(store, name="Sam Lee", language="en", household=3, income=210_000):
    return intakes.add_person(
        store,
        ACTOR,
        full_name=name,
        language=language,
        household_size=household,
        monthly_income_cents=income,
    )


def make_matter(clinic, name="Sam Lee", issue="housing", adverse=(), **person_kwargs):
    store = clinic["store"]
    person = make_person(store, name=name, **person_kwargs)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area=issue,
        summary="Needs help",
        received_on="2026-01-05",
        adverse_parties=list(adverse),
    )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    matter = intakes.accept_intake(
        store,
        ACTOR,
        intake["id"],
        title=f"{name} matter",
        opened_on="2026-01-06",
        lead_staff_id=clinic["attorney"]["id"],
    )
    return person, intake, matter


@pytest.fixture
def uk_limits():
    """Choose the sourced UK rules explicitly in national boundary tests."""
    from casebridge import national

    with national.use(settings.UNITED_KINGDOM):
        yield


@pytest.fixture
def desk_on(monkeypatch):
    def move(day):
        monkeypatch.setattr(desk_day, "DESK_DAY", desk_day._RealDate.fromisoformat(day))
        monkeypatch.setattr(
            desk_day, "_DESK_START", desk_day._RealDatetime.fromisoformat(day + "T09:00:00")
        )
        desk_day.reset_clock()

    return move
