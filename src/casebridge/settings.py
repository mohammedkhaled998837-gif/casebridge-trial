"""Named country settings and explicit user choices.

Page-one rule: every rule, rate, limit and file format names its
source with a link; a rule that belongs to one country is a setting
with the name of that country; what has no source is chosen by the
user, never made up. This module is the one place those values live
for the merger to wire in. Country values below were verified
against the linked source on 2026-12-29; user-choice values have no
defaults on purpose -- constructing them without a choice is an
error naming the choice the clinic must make. Operations only: no
legal advice, and a country setting records an operational limit,
not an assessment of any person's case.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import ValidationError
from .money import (
    CURRENCY_EXPONENTS as CURRENCY_EXPONENTS,
    currency_exponent as currency_exponent,
    format_entry_money as format_entry_money,
    format_money as format_money,
    normalise_currency as normalise_currency,
    parse_money_minor as parse_money_minor,
)

# Verified source links (opened/searched 2026-12-29). Never add a
# link here that was not actually checked.
SOURCES = {
    "iso8601_date": "https://science.data.nasa.gov/fits/documentation/iso-time",
    "rfc3339_timestamp": "https://datatracker.ietf.org/doc/html/rfc3339.html",
    "rfc4180_csv": "https://ftp.nic.ad.jp/rfc/inline-errata/rfc4180.html",
    "bcp47_language": "https://rfc.akl.run/rfc5646",
    "sqlite_file_format": "http://www.sqlite.org/fileformat.html",
    "rfc8259_json": "https://greenbytes.de/tech/specs/rfc8259.html",
    "uk_daily_rest": "https://www.gov.uk/rest-breaks-work/print",
    "gb_hot_cold_water": "https://www.hse.gov.uk/legionnaires/hot-and-cold.htm",
    "gb_co2_ventilation": "https://www.Hse.Gov.UK/ventilation/using-co2-monitors.htm",
    "england_oil_bund": "https://www.gov.uk/oil-storage-regulations-and-safety/print",
}


@dataclass(frozen=True)
class CountrySettings:
    """Operational limits that belong to one named country."""

    country: str
    daily_rest_minutes: int
    hot_water_stored_min_c: int
    hot_water_outlet_min_c: int
    cold_water_below_c: int
    co2_action_ppm: int
    oil_bund_percent: int
    source_keys: tuple[str, ...]

    def source_links(self) -> dict[str, str]:
        return {key: SOURCES[key] for key in self.source_keys}


# United Kingdom / Great Britain / England values, each from the
# linked source: 11 hours' daily rest (GOV.UK rest breaks); hot
# water stored at least 60C, 50C at outlets within a minute, cold
# below 20C (HSE legionella guidance); CO2 consistently above
# 1500ppm indicates poor ventilation (HSE ventilation guidance);
# an oil bund holds 110% of the tank's capacity (GOV.UK oil
# storage, England regulations). Other countries are added only
# with their own verified source, never by copying these numbers.
UNITED_KINGDOM = CountrySettings(
    country="United Kingdom",
    daily_rest_minutes=11 * 60,
    hot_water_stored_min_c=60,
    hot_water_outlet_min_c=50,
    cold_water_below_c=20,
    co2_action_ppm=1500,
    oil_bund_percent=110,
    source_keys=("uk_daily_rest", "gb_hot_cold_water", "gb_co2_ventilation", "england_oil_bund"),
)

COUNTRIES = {UNITED_KINGDOM.country.casefold(): UNITED_KINGDOM}


def country_settings(country: object) -> CountrySettings:
    """The named country's settings; unknown names are refused.

    Refusing beats guessing: applying one country's limits in
    another country is exactly the mistake this setting prevents.
    """
    if not isinstance(country, str) or country.strip().casefold() not in COUNTRIES:
        known = ", ".join(sorted(s.country for s in COUNTRIES.values()))
        raise ValidationError(
            f"country must name a country with sourced settings ({known}); "
            "add your country with its source instead of reusing another country's limits"
        )
    return COUNTRIES[country.strip().casefold()]


# Numeric limit fields of CountrySettings, in declaration order.
COUNTRY_LIMIT_FIELDS = (
    "daily_rest_minutes",
    "hot_water_stored_min_c",
    "hot_water_outlet_min_c",
    "cold_water_below_c",
    "co2_action_ppm",
    "oil_bund_percent",
)

# Which source backs each limit field.
COUNTRY_LIMIT_SOURCES = {
    "daily_rest_minutes": "uk_daily_rest",
    "hot_water_stored_min_c": "gb_hot_cold_water",
    "hot_water_outlet_min_c": "gb_hot_cold_water",
    "cold_water_below_c": "gb_hot_cold_water",
    "co2_action_ppm": "gb_co2_ventilation",
    "oil_bund_percent": "england_oil_bund",
}


def country_limit(country: object, field: str) -> int:
    """One named country's sourced limit, or a plain refusal.

    For the merger to replace every bare UK constant below: pass
    the country the clinic named and the limit field, get that
    country's sourced number. An unknown country is refused by
    country_settings (never another country's number), and an
    unknown field is refused naming the known fields, so a typo
    cannot silently pick a different limit.
    """
    if field not in COUNTRY_LIMIT_FIELDS:
        raise ValidationError(
            f"unknown country limit '{field}'; known limits are: " + ", ".join(COUNTRY_LIMIT_FIELDS)
        )
    return int(getattr(country_settings(country), field))


# Shape examples only, never defaults: each shows the form of the
# clinic's own number so an error can point at what to write.
CHOICE_EXAMPLES = {
    "eligibility_base_cents": 180000,
    "eligibility_per_person_cents": 65000,
    "eligibility_borderline_percent": 125,
    "staff_capacity": 20,
    "receipt_threshold_cents": 2500,
    "supervisor_threshold_cents": 50000,
    "small_cell_threshold": 5,
    "attention_within_days": 14,
}


# Plain meaning of each choice in English, plus
# where the clinic gets its own published number. The merger can
# show this guide as-is; examples stay shape-only, never defaults.
CHOICE_GUIDE = {
    "eligibility_base_cents": (
        "base income limit for one person, whole units in, minor stored",
        "the clinic's published screening policy",
    ),
    "eligibility_per_person_cents": (
        "amount added per extra household member, whole units in, minor stored",
        "the clinic's published screening policy",
    ),
    "eligibility_borderline_percent": (
        "borderline band percent above the limit (100 = no band)",
        "the clinic's published screening policy",
    ),
    "staff_capacity": (
        "maximum open matters per staff member",
        "the clinic's staffing policy / rota decision",
    ),
    "receipt_threshold_cents": (
        "amount at or above which a receipt is required, whole units in, minor stored",
        "the clinic's finance policy",
    ),
    "supervisor_threshold_cents": (
        "amount at or above which supervisor approval is required, whole units in, minor stored",
        "the clinic's finance policy",
    ),
    "small_cell_threshold": (
        "smallest count shown in a report cell without suppression",
        "the clinic's reporting/privacy policy",
    ),
    "attention_within_days": (
        "days ahead shown in the attention report",
        "the clinic's diary/review routine",
    ),
}

CHOICE_FIELDS = tuple(CHOICE_GUIDE)
# Every choice but the borderline band must be a positive whole
# number; the band has its own floor and is checked separately.
POSITIVE_CHOICE_FIELDS = tuple(
    name for name in CHOICE_FIELDS if name != "eligibility_borderline_percent"
)


def missing_choice_fields(data: object) -> tuple[str, ...]:
    """Choice fields absent from a parsed choices object, in order."""
    if not isinstance(data, dict):
        return CHOICE_FIELDS
    return tuple(name for name in CHOICE_FIELDS if name not in data)


def missing_choices_message(data: object) -> str:
    """Plain list of missing choices, or '' when complete.

    Each missing field is named in English with a shape example
    (example only) and where the clinic's own number comes from.
    """
    missing = missing_choice_fields(data)
    if not missing:
        return ""
    lines = ["missing clinic choices:"]
    for name in missing:
        english, source = CHOICE_GUIDE[name]
        lines.append(
            f"- {name}: {english}; "
            f"shape example only: {CHOICE_EXAMPLES[name]}; "
            f"your number from: {source}"
        )
    lines.append("the program does not invent these numbers")
    return "\n".join(lines)


@dataclass(frozen=True)
class UserChoiceSettings:
    """Clinic-chosen values with no external source.

    Every field is required. The screening bands, capacities and
    thresholds a clinic works to are its own published policy, so
    the program must not invent them: a missing choice is an error
    naming what the clinic has to decide, in plain words.
    """

    eligibility_base_cents: int
    eligibility_per_person_cents: int
    eligibility_borderline_percent: int
    staff_capacity: int
    receipt_threshold_cents: int
    supervisor_threshold_cents: int
    small_cell_threshold: int
    attention_within_days: int
    # Clinic-chosen IANA timezone name (e.g. Africa/Cairo,
    # Europe/London); empty = not chosen yet, never invented.
    # Source: IANA Time Zone Database https://www.iana.org/time-zones
    clinic_timezone: str = ""
    # Clinic-chosen ISO 4217 alphabetic currency code; empty = not
    # chosen yet, never a default. Amounts are integer minor units;
    # exponent per ISO 4217 (JPY 0, KWD 3, most 2).
    # Source: https://www.iso.org/iso-4217-currency-codes.html
    clinic_currency: str = ""

    def __post_init__(self) -> None:
        for name in POSITIVE_CHOICE_FIELDS:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValidationError(
                    f"{name} is your clinic's choice and must be a positive whole "
                    f"number like {CHOICE_EXAMPLES[name]} (example only), not "
                    f"{value!r}; the program does not invent it"
                )
        borderline = self.eligibility_borderline_percent
        if isinstance(borderline, bool) or not isinstance(borderline, int) or borderline < 100:
            raise ValidationError(
                "eligibility_borderline_percent is your clinic's choice and must be "
                "a whole number of at least 100 like "
                f"{CHOICE_EXAMPLES['eligibility_borderline_percent']} (example only; "
                f"100 means no borderline band), not {borderline!r}"
            )
        # Money caps: a typo adding zeros must not make everyone
        # eligible; caps match person/expense amount ceilings.
        for name, cap in (
            ("eligibility_base_cents", 100_000_000),
            ("eligibility_per_person_cents", 100_000_000),
            ("receipt_threshold_cents", 1_000_000_000),
            ("supervisor_threshold_cents", 1_000_000_000),
            ("staff_capacity", 500),
            ("small_cell_threshold", 100),
            ("attention_within_days", 3650),
        ):
            if getattr(self, name) > cap:
                raise ValidationError(f"{name} must be at most {cap}; check for extra zeros")
        if self.eligibility_borderline_percent > 1000:
            raise ValidationError(
                "eligibility_borderline_percent must be at most 1000; check for extra zeros"
            )
        if self.clinic_currency:
            try:
                currency_exponent(self.clinic_currency)
            except ValueError:
                raise ValidationError(
                    "clinic_currency must be an ISO 4217 currency code "
                    "like EGP, GBP or JPY (https://www.iso.org/"
                    f"iso-4217-currency-codes.html), not {self.clinic_currency!r}; "
                    "check for a typo"
                ) from None
        if self.clinic_timezone:
            try:
                ZoneInfo(self.clinic_timezone)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValidationError(
                    "clinic_timezone must be an IANA timezone name like "
                    "Africa/Cairo or Europe/London (IANA Time Zone "
                    "Database https://www.iana.org/time-zones), not "
                    f"{self.clinic_timezone!r}"
                ) from None

    def eligibility_limit_cents(self, household_size: int) -> int:
        if isinstance(household_size, bool) or not isinstance(household_size, int):
            raise ValidationError("household_size must be a whole number")
        if household_size < 1:
            raise ValidationError("household_size must be at least 1")
        return self.eligibility_base_cents + self.eligibility_per_person_cents * (
            household_size - 1
        )


def clinic_zone(clinic_timezone: str = "") -> ZoneInfo | None:
    """The clinic's chosen IANA zone, or None when not chosen yet.

    Empty means the clinic has not chosen; callers then fall back to
    the device date (today) or UTC day bounds (periods), the same
    fallbacks the screen already used -- never an invented zone.
    Source: IANA Time Zone Database https://www.iana.org/time-zones
    """
    name = str(clinic_timezone or "").strip()
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValidationError(
            "clinic_timezone must be an IANA timezone name like "
            "Africa/Cairo or Europe/London (IANA Time Zone "
            f"Database https://www.iana.org/time-zones), not {name!r}"
        ) from None


def clinic_now(zone: ZoneInfo) -> datetime:
    return datetime.now(zone)


def clinic_today(clinic_timezone: str = "") -> date:
    """Today at the clinic, not on the device.

    A device set to UTC still says yesterday at 00:30 in Cairo; the
    clinic's day has already turned, and every "today" in intakes
    and reports must turn with it.
    """
    zone = clinic_zone(clinic_timezone)
    return clinic_now(zone).date() if zone is not None else date.today()


def clinic_day_bounds(
    since: date | None, until: date | None, clinic_timezone: str = ""
) -> tuple[datetime | None, datetime | None]:
    """Half-open instant bounds [since 00:00, until+1 00:00) clinic time.

    A period of clinic days covers instants from clinic midnight on
    the first day up to, not including, clinic midnight after the
    last -- never the UTC date an instant was written in.
    """
    # timezone.utc, not ZoneInfo("UTC"): the fallback must work even
    # where no IANA database is installed (Windows without tzdata).
    zone = clinic_zone(clinic_timezone) or timezone.utc
    start = datetime.combine(since, time.min, zone) if since is not None else None
    end = datetime.combine(until + timedelta(days=1), time.min, zone) if until is not None else None
    return start, end


def in_clinic_period(
    starts_at: object, since: date | None, until: date | None, clinic_timezone: str = ""
) -> bool:
    """Whether an instant falls in a period of clinic days."""
    raw = str(starts_at)
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError(
            f"starts_at {raw!r} is not a timestamp like 2026-01-07T10:00:00+02:00; "
            "fix that record before reporting on it"
        ) from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    start, end = clinic_day_bounds(since, until, clinic_timezone)
    return (start is None or moment >= start) and (end is None or moment < end)


def load_user_choices(path: str | Path) -> UserChoiceSettings:
    """Load the clinic's own choices from its JSON file.

    The file is the clinic's published policy written down once:
    every field is required, unknown fields are refused, and a
    missing file or field names what the clinic must decide. The
    program never fills a value in.
    """
    try:
        # utf-8-sig: a BOM from an ordinary editor is not a mistake.
        raw = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        # A choices file saved in a broken encoding is corrupt input,
        # not a crash: name it like every other unreadable choices
        # file so the today page falls back instead of falling over.
        raise ValidationError(
            f"clinic choices file {path} is not readable UTF-8 text ({exc}); "
            "re-save it as UTF-8 with your clinic's own published numbers, like "
            f"{json.dumps(CHOICE_EXAMPLES)} (examples only, use your numbers)"
        ) from None
    except OSError as exc:
        raise ValidationError(
            f"clinic choices file {path} cannot be read ({exc.strerror or exc}); "
            "create it with your clinic's own published numbers, like "
            f"{json.dumps(CHOICE_EXAMPLES)} (examples only, use your numbers)"
        ) from None

    def no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        data: dict[str, object] = {}
        for key, value in pairs:
            if key in data:
                raise ValidationError(
                    f"clinic choices file {path} sets '{key}' twice; keep one "
                    "line with your clinic's number so nothing is silently replaced"
                )
            data[key] = value
        return data

    try:
        data = json.loads(raw, object_pairs_hook=no_duplicate_keys)
    except json.JSONDecodeError as exc:
        hint = (
            "; numbers must use Western digits like 180000, not Arabic-Indic digits"
            if any("\u0660" <= char <= "\u0669" or "\u06f0" <= char <= "\u06f9" for char in raw)
            else ""
        )
        raise ValidationError(
            f"clinic choices file {path} is not valid JSON: {exc}{hint}; "
            f"shape example: {json.dumps(CHOICE_EXAMPLES)} (examples only)"
        ) from None
    if not isinstance(data, dict):
        raise ValidationError(f"clinic choices file {path} must contain a JSON object")
    fields = CHOICE_FIELDS
    unknown = sorted(set(data) - set(fields) - {"clinic_timezone", "clinic_currency"})
    if unknown:
        raise ValidationError(
            f"clinic choices file {path} has unknown field(s): {', '.join(unknown)}; "
            f"known fields are: {', '.join(fields)} (check for a misspelling)"
        )
    missing = [name for name in fields if name not in data]
    if missing:
        examples = ", ".join(f'"{name}": {CHOICE_EXAMPLES[name]}' for name in missing)
        raise ValidationError(
            f"clinic choices file {path} is missing your clinic's choice for: "
            + ", ".join(missing)
            + f"; add each with your own number, shape example: {examples} "
            "(examples only); the program does not invent these numbers\n"
            + missing_choices_message(data)
        )
    return UserChoiceSettings(
        **{name: data[name] for name in fields},
        clinic_timezone=str(data.get("clinic_timezone", "") or ""),
        clinic_currency=str(data.get("clinic_currency", "") or "").upper(),
    )


def require_choice(choices: UserChoiceSettings | None, field: str) -> int:
    """Typed accessor: the clinic's chosen value, or a plain error.

    For the merger to replace every remaining function default:
    pass the loaded choices (or None when no file was given) and
    get the clinic's number, never an invented one. Unknown field
    names are refused so a typo cannot silently pick a default.
    """
    if field not in CHOICE_FIELDS:
        raise ValidationError(
            f"unknown clinic choice '{field}'; known choices are: " + ", ".join(CHOICE_FIELDS)
        )
    if choices is None:
        raise ValidationError(
            "clinic choices file is required for this command; "
            "the program does not invent these numbers\n" + missing_choices_message({})
        )
    return int(getattr(choices, field))


def choices_readiness_summary(data: object) -> str:
    """Plain readiness summary of a parsed clinic choices object.

    Ready means: an object with exactly the 8 known fields, each a
    positive whole number (borderline at least 100). Anything else
    lists every problem at once -- missing, unknown and invalid --
    so the clinic fixes its file in one pass. Never fills a value.
    """
    if not isinstance(data, dict):
        return (
            "clinic choices not ready: must be a JSON object with the 8 fields; "
            "the program does not invent these numbers"
        )
    problems: list[str] = []
    missing = missing_choice_fields(data)
    if missing:
        problems.append(missing_choices_message(data))
    unknown = sorted(set(data) - set(CHOICE_FIELDS))
    if unknown:
        problems.append(
            "unknown field(s): "
            + ", ".join(unknown)
            + "; known fields are: "
            + ", ".join(CHOICE_FIELDS)
        )
    for name in CHOICE_FIELDS:
        if name not in data:
            continue
        value = data[name]
        floor = 100 if name == "eligibility_borderline_percent" else 1
        if isinstance(value, bool) or not isinstance(value, int) or value < floor:
            problems.append(
                f"- {name}: must be a whole "
                f"number of at least {floor}, like {CHOICE_EXAMPLES[name]} "
                f"(example only), not {value!r}"
            )
    if problems:
        return "clinic choices not ready:\n" + "\n".join(problems)
    return "clinic choices ready: all 8 fields present with the clinic's own numbers"
