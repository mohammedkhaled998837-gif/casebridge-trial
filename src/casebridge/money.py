"""Money entry, formatting and ISO 4217 currency exponents.

Money is integer minor units everywhere; a plain ``75`` typed by
staff means 75.00 whole units, and the multiplier comes from the
chosen currency's minor unit. Split out of ``settings`` so the
country/choice settings and the money rules each stay readable;
``settings`` re-exports these names for existing callers.
"""

import re

# ISO 4217 alphabetic currency codes and minor-unit exponents.
# Source: https://www.iso.org/iso-4217-currency-codes.html
# Exponent 0 = no minor unit in use, 3 = thousandths, else 2.
# An unknown code is refused, never guessed as exponent 2: a typo
# like KWR for KRW would otherwise store money x100 silently.
# ZWG (Zimbabwe Gold, exponent 2) is current since 2024; historic
# ZWL stays so old clinic records keep reading at exponent 2.
_CURRENCY_CODES = (
    "AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND "
    "BOB BRL BSD BTN BWP BYN BZD CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF "
    "DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD "
    "HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW "
    "KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR "
    "MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN "
    "PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP STN "
    "SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES "
    "VND VUV WST XAF XCD XOF XPF YER ZAR ZMW ZWG ZWL"
).split()
CURRENCY_EXPONENTS: dict[str, int] = {code: 2 for code in _CURRENCY_CODES}
CURRENCY_EXPONENTS.update(
    dict.fromkeys("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF".split(), 0)
)
CURRENCY_EXPONENTS.update(dict.fromkeys("BHD IQD JOD KWD LYD OMR TND".split(), 3))


def normalise_currency(currency: str = "") -> str:
    """A currency code as stored and compared: trimmed, upper case.

    Empty stays empty: no currency chosen is a state the caller
    names, never a code this helper invents.
    """
    return (currency or "").strip().upper()


def currency_exponent(currency: str = "") -> int:
    """ISO 4217 minor-unit exponent; unchosen currency keeps the
    two-place entry convention until the clinic chooses one, and an
    unknown code is refused naming it instead of guessed."""
    code = normalise_currency(currency)
    if not code:
        return 2
    if code not in CURRENCY_EXPONENTS:
        raise ValueError(
            f"currency {code!r} is not an ISO 4217 currency code "
            "(https://www.iso.org/iso-4217-currency-codes.html); "
            "check for a typo, money is never stored at a guessed exponent"
        )
    return CURRENCY_EXPONENTS[code]


def _minor_text(minor_units: int, exponent: int, *, grouped: bool) -> str:
    """Minor units as decimal text at ``exponent`` places.

    The one rendering both money formatters share: grouped with
    thousands commas for display, plain for entry fields that must
    parse back unchanged.
    """
    sign = "-" if minor_units < 0 else ""
    whole, frac = divmod(abs(minor_units), 10**exponent)
    whole_text = f"{whole:,}" if grouped else str(whole)
    if exponent == 0:
        return f"{sign}{whole_text}"
    return f"{sign}{whole_text}.{frac:0{exponent}d}"


def format_money(minor_units: int, currency: str = "") -> str:
    """Integer minor units as a hand-checkable amount in the clinic's
    chosen ISO 4217 currency; no currency chosen = say so, no guess."""
    currency = normalise_currency(currency)
    if not currency:
        return f"{minor_units} minor units (choose clinic currency)"
    return f"{_minor_text(minor_units, currency_exponent(currency), grouped=True)} {currency}"


def format_entry_money(minor_units: int, currency: str = "") -> str:
    """Minor units as the plain entry text ``parse_money_minor`` reads
    back unchanged: no thousands commas, no currency suffix, fraction
    at the currency's ISO 4217 exponent. A form field prefilled with
    this value resaves to the same stored amount in any currency."""
    return _minor_text(minor_units, currency_exponent(currency), grouped=False)


def parse_money_minor(raw: str, field: str = "amount_cents", currency: str = "") -> int:
    """Exact money entry as integer minor units of ``currency``.

    The multiplier is the chosen currency's ISO 4217 exponent:
    ``75.00`` JPY is 75 (no minor unit), ``75.500`` KWD is 75500
    fils, and ``75.50`` in a two-place currency is 7550. A plain
    integer is whole units. Fraction digits beyond the exponent
    are accepted only when they are all zero (``75.00`` JPY), never
    rounded. Commas, underscores, a bare point, or text are refused
    naming the field. No float is used.
    """
    exponent = currency_exponent(currency)
    text = (raw or "").strip()
    if "_" in text:
        raise ValueError(f"{field} must be a plain number without underscores, not {raw!r}")
    match = re.fullmatch(r"(-?)(\d+)(?:\.(\d+))?", text)
    frac = match.group(3) or "" if match else ""
    if (
        match is None
        or len(frac) > max(exponent, 2)
        or any(digit != "0" for digit in frac[exponent:])
    ):
        places = "no" if exponent == 0 else str(exponent)
        raise ValueError(
            f"{field} must be whole units like 75 or an exact decimal "
            f"amount with {places} decimal places for "
            f"{normalise_currency(currency) if currency else 'THE CHOSEN CURRENCY'} "
            f"(no commas), not {raw!r}"
        )
    sign: str = match.group(1)
    whole: str = match.group(2)
    minor: int = int(whole) * 10**exponent + int(frac[:exponent].ljust(exponent, "0") or "0")
    return -minor if sign else minor
