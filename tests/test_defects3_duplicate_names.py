"""Duplicate guards must fold accents/spacing the same way on both
sides: María Díaz and Maria Diaz are the same staff member."""

import pytest
from conftest import ACTOR

from casebridge import intakes
from casebridge.errors import RuleError


def test_add_staff_accent_variant_is_duplicate(clinic):
    store = clinic["store"]
    intakes.add_staff(store, ACTOR, name="María Díaz", role="paralegal", languages="es", capacity=5)
    with pytest.raises(RuleError, match="already exists"):
        intakes.add_staff(
            store, ACTOR, name="Maria  Diaz", role="paralegal", languages="es", capacity=5
        )


def test_add_interpreter_accent_variant_is_duplicate(clinic):
    store = clinic["store"]
    intakes.add_interpreter(store, ACTOR, name="José O'Neil", languages="es")
    with pytest.raises(RuleError, match="already exists"):
        intakes.add_interpreter(store, ACTOR, name="Jose ONeil", languages="es")


def test_update_staff_to_accent_variant_is_duplicate(clinic):
    store = clinic["store"]
    intakes.add_staff(store, ACTOR, name="María Díaz", role="paralegal", languages="es", capacity=5)
    other = intakes.add_staff(
        store, ACTOR, name="Jo Kim", role="paralegal", languages="ko", capacity=5
    )
    with pytest.raises(RuleError, match="already exists"):
        intakes.update_staff(
            store, ACTOR, other["id"], name="Maria Diaz", role="paralegal", languages="ko"
        )


def test_update_interpreter_to_accent_variant_is_duplicate(clinic):
    store = clinic["store"]
    intakes.add_interpreter(store, ACTOR, name="José O'Neil", languages="es")
    other = intakes.add_interpreter(store, ACTOR, name="Jo Kim", languages="ko")
    with pytest.raises(RuleError, match="already exists"):
        intakes.update_interpreter(store, ACTOR, other["id"], name="Jose ONeil", languages="ko")
