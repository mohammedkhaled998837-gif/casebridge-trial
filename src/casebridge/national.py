"""Scope sourced limits to the current request, including nested reports."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from .errors import ValidationError
from .settings import COUNTRIES, COUNTRY_LIMIT_FIELDS, CountrySettings

_current: ContextVar[CountrySettings | None] = ContextVar("country", default=None)


def lookup(name: str) -> CountrySettings | None:
    return COUNTRIES.get(name.strip().casefold())


@contextmanager
def use(country: CountrySettings | None) -> Iterator[None]:
    token = _current.set(country)
    try:
        yield
    finally:
        _current.reset(token)


def selected() -> CountrySettings | None:
    return _current.get()


def omissions(command: str) -> list[str]:
    if selected() is not None:
        return []
    if command in ("report-attention", "health", "status", "metrics"):
        return list(COUNTRY_LIMIT_FIELDS)
    for prefix, fields in (
        ("rota-", ("daily_rest_minutes",)),
        ("air-", ("co2_action_ppm",)),
        ("water-heater-", ("hot_water_stored_min_c",)),
        ("water-outlet-", ("hot_water_outlet_min_c", "cold_water_below_c")),
        ("water-check-", ("hot_water_outlet_min_c", "cold_water_below_c")),
        ("fuel-tank-", ("oil_bund_percent",)),
    ):
        if command.startswith(prefix) or command in (
            "report-" + prefix.rstrip("-"),
            "report-" + prefix.rstrip("-") + "s",
        ):
            return list(fields)
    if command in ("report-water", "water-check"):
        return ["hot_water_outlet_min_c", "cold_water_below_c"]
    return []


def notice(command: str) -> dict[str, list[str]]:
    fields = omissions(command)
    return {"omitted_limits": fields} if fields else {}


def storage_minimum() -> int:
    country = selected()
    if country is None:
        raise ValidationError("use water-heater-add --min-stored-temp-c with the site limit")
    return country.hot_water_stored_min_c
