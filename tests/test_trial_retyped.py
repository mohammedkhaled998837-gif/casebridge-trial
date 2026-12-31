"""An entry voided and typed again counts once, whatever words the clerk uses.

Spent on 20 November, put right on 11 December. November keeps
1,583.33 of grant spending and 119.05 in the petty cash box.
"""

import pytest

from casebridge import cli, funding, petty_cash, screen_funding
from casebridge.errors import RuleError, ValidationError
from tests.conftest import ACTOR
from tests.test_trial_postings import BUY, DEC, NOV, _costs, _grant, _petty


def _lines(store, day):
    rows = store.conn.execute(
        "SELECT category, SUM(amount_cents) FROM grant_expenses"
        " WHERE COALESCE(posted_on, spent_on) <= ? AND (voided = 0 OR voided_on > ?)"
        " GROUP BY category",
        (day, day),
    )
    return {row[0]: row[1] for row in rows}


def _spent_now(store, grant):
    lines = funding.grant_detail(store.conn, grant)["budget_lines"]
    return {line["category"]: line["spent_cents"] for line in lines}


def _expense(store, grant, words, amount=33333, category="supplies", day=BUY, **answer):
    return funding.add_expense(
        store,
        ACTOR,
        grant,
        category=category,
        amount_cents=amount,
        spent_on=day,
        description=words,
        **answer,
    )


def _spend(store, cash, words, amount=570, day=BUY, **answer):
    return petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=cash,
        kind="spend",
        amount_cents=amount,
        occurred_on=day,
        description=words,
        **answer,
    )


@pytest.fixture
def books(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    grant, cash = _grant(store), _petty(clinic)
    desk_on(DEC)
    return store, grant, cash


def test_other_words_ask_and_then_count_once(books, desk_on):
    store, grant, cash = books
    funding.void_expense(store, ACTOR, 2, reason="amount")
    petty_cash.void_transaction(store, ACTOR, 3, reason="amount")
    with pytest.raises(RuleError, match=r"--replaces 2\).*--separate"):
        _expense(store, grant, "printer paper", 23333)
    with pytest.raises(RuleError, match=r"--replaces 3\).*--separate"):
        _spend(store, cash, "blue pens")
    assert _costs(store, NOV)[:2] == (158333, 11905)
    _expense(store, grant, "printer paper", 23333, replaces=2)
    _spend(store, cash, "blue pens", replaces=3)
    assert _costs(store, NOV)[:2] == _costs(store, "2026-12-10")[:2] == (158333, 11905)
    assert _costs(store, DEC)[:2] == (148333, 12085)
    with pytest.raises(RuleError, match="not a voided entry here"):
        _expense(store, grant, "more paper", replaces=2)
    with pytest.raises(RuleError, match="not a voided entry here"):
        _spend(store, cash, "more pens", replaces=2)


def test_a_separate_purchase_of_the_same_day_still_goes_in(books):
    store, grant, cash = books
    funding.void_expense(store, ACTOR, 2, reason="never bought")
    petty_cash.void_transaction(store, ACTOR, 3, reason="never bought")
    _expense(store, grant, "toner", 5000, separate=True)
    _spend(store, cash, "stamps", 200, separate=True)
    # Late purchases belong to November: 1,583.33 + 50.00 and 119.05 - 2.00.
    assert _costs(store, NOV)[:2] == (163333, 11705)
    # The voids belong to December: 1,250.00 + 50.00 and 119.05 + 7.50 - 2.00.
    assert _costs(store, DEC)[:2] == (130000, 12455)
    with pytest.raises(ValidationError, match="not both"):
        _expense(store, grant, "toner", replaces=2, separate=True)


def test_the_wrong_purchase_day_is_asked_about_too(books):
    store, grant, cash = books
    funding.void_expense(store, ACTOR, 2, reason="wrong day")
    petty_cash.void_transaction(store, ACTOR, 3, reason="wrong day")
    with pytest.raises(RuleError, match="--replaces 2"):
        _expense(store, grant, "supplies", day="2026-11-19")
    with pytest.raises(RuleError, match="--replaces 3"):
        _spend(store, cash, "pens", 750, day="2026-11-19")
    _expense(store, grant, "supplies", day="2026-11-19", replaces=2)
    _spend(store, cash, "pens", 750, day="2026-11-19", replaces=3)
    assert _costs(store, NOV)[:2] == _costs(store, DEC)[:2] == (158333, 11905)


@pytest.mark.parametrize("way", ["correct", "void first", "retype"])
def test_a_wrong_category_moves_from_the_correction_day(books, way):
    store, grant, _ = books
    if way != "correct":
        funding.void_expense(store, ACTOR, 2, reason="wrong line")
    if way == "retype":
        with pytest.raises(RuleError, match="--replaces 2"):
            _expense(store, grant, "supplies", category="staff")
        _expense(store, grant, "supplies", category="staff", replaces=2)
    else:
        row = funding.correct_expense(store, ACTOR, 2, category="staff", reason="wrong line")
        assert (row["amount_cents"], row["spent_on"], row["description"]) == (
            33333,
            BUY,
            "supplies",
        )
    assert _lines(store, NOV) == {"supplies": 33333, "staff": 125000}
    assert _lines(store, DEC) == {"staff": 158333}
    assert _spent_now(store, grant) == {"staff": 158333, "supplies": 0}
    assert _costs(store, NOV)[0] == _costs(store, DEC)[0] == 158333


def test_words_and_petty_category_can_be_corrected(books):
    store, _, _ = books
    row = funding.correct_expense(store, ACTOR, 2, description="printer paper", reason="words")
    assert (row["description"], row["category"], row["amount_cents"]) == (
        "printer paper",
        "supplies",
        33333,
    )
    petty_cash.correct_transaction(
        store, ACTOR, 3, category="stationery", description="blue pens", reason="line"
    )
    row = store.conn.execute(
        "SELECT category, description, amount_cents FROM petty_transactions WHERE corrects_id = 3"
    ).fetchone()
    assert tuple(row) == ("stationery", "blue pens", 750)
    assert _costs(store, NOV)[:2] == _costs(store, DEC)[:2] == (158333, 11905)
    for correct in (funding.correct_expense, petty_cash.correct_transaction):
        with pytest.raises(ValidationError, match="amount_cents, category or description"):
            correct(store, ACTOR, 1, reason="nothing")
    with pytest.raises(ValidationError, match="category"):
        petty_cash.correct_transaction(store, ACTOR, 3, category="pets", reason="line")
    with pytest.raises(RuleError, match="no budget line"):
        funding.correct_expense(store, ACTOR, 2, category="rent", reason="line")
    assert _costs(store, DEC)[:2] == (158333, 11905)


def test_the_commands_take_the_answers(books, capsys):
    store, _, _ = books
    db = store.conn.execute("PRAGMA database_list").fetchone()[2]

    def run(*words):
        code = cli.main(["--db", db, "--actor", "Ana Ruiz", *words])
        out = capsys.readouterr()
        return code, out.out + out.err

    code, said = run("grant-expense-void", "2", "--reason", "line")
    assert code == 0, said
    entry = ("--category", "staff", "--amount-cents", "333.33", "--spent-on", BUY)
    code, said = run("grant-expense", "1", *entry, "--description", "printer paper")
    assert code == 1 and "--replaces 2" in said and "--separate" in said
    code, said = run("grant-expense", "--separate", "1", *entry, "--description", "toner")
    assert code == 0, said
    code, said = run("grant-expense-correct", "2", "--category", "staff", "--reason", "line")
    assert code == 0, said
    assert _lines(store, NOV) == {"supplies": 33333, "staff": 158333}
    assert _lines(store, DEC) == {"staff": 191666}
    code, said = run(
        "petty-transaction-correct", "3", "--category", "stationery", "--reason", "line"
    )
    assert code == 0, said
    assert _costs(store, DEC)[1] == 11905


def test_the_screen_form_takes_the_answers(books):
    store, grant, _ = books
    funding.void_expense(store, ACTOR, 2, reason="amount")
    screen = type("Screen", (), {"store": store})()
    page = screen_funding.page_funding(screen, {"token": "t"})
    assert 'name="replaces"' in page and 'name="separate"' in page
    form = {
        "grant_id": str(grant),
        "category": "supplies",
        "amount_cents": "233.33",
        "spent_on": BUY,
        "description": "printer paper",
        "replaces": "",
    }

    def send(**more):
        return screen_funding.handle_funding(screen, "/grant-expense", form | more, None, ACTOR)

    with pytest.raises(RuleError, match="separate"):
        send()
    assert "grant expense id=" in send(replaces="2")
    assert _costs(store, NOV)[0] == 158333
    assert _costs(store, DEC)[0] == 148333
    funding.void_expense(store, ACTOR, 3, reason="again")
    assert "grant expense id=" in send(description="toner", amount_cents="50", separate="yes")
    assert _costs(store, NOV)[0] == 163333
