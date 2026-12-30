"""ZWG (Zimbabwe Gold) is a current ISO 4217 code with exponent 2."""

from casebridge import funding, settings


def test_zwg_money_entry_and_grant_currency():
    # Hand total: 75.25 ZWG = 75*100 + 25 = 7525 minor units.
    assert settings.currency_exponent("ZWG") == 2
    assert settings.parse_money_minor("75.25", currency="ZWG") == 7525
    assert settings.parse_money_minor("75", currency="ZWG") == 7500
    assert settings.format_money(7525, "ZWG") == "75.25 ZWG"
    assert "ZWG" in funding.ISO_4217
