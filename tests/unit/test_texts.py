from datetime import date

import pytest

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.texts.formatting import (
    format_date,
    format_decimal,
    format_duration,
    format_integer,
    format_stars,
)
from perfil_cinefilo.texts.locale_resolution import resolve_locale
from perfil_cinefilo.texts.messages import load_messages, placeholders


def test_rn67_every_message_exists_in_both_locales_with_the_same_placeholders():
    portuguese = load_messages(Locale.PORTUGUESE).entries
    english = load_messages(Locale.ENGLISH).entries

    assert portuguese.keys() == english.keys()
    for key in portuguese:
        assert placeholders(portuguese[key]) == placeholders(english[key]), key


@pytest.mark.parametrize("locale", list(Locale))
def test_rn67_every_error_code_has_a_message(locale: Locale):
    messages = load_messages(locale)

    for code in ErrorCode:
        assert messages.render_error(InputError(code))


@pytest.mark.parametrize(
    ("preference", "expected"),
    [
        (None, Locale.PORTUGUESE),
        ("", Locale.PORTUGUESE),
        ("en", Locale.ENGLISH),
        ("pt-BR", Locale.PORTUGUESE),
        ("en-US,en;q=0.9,pt-BR;q=0.8", Locale.ENGLISH),
        ("pt-BR;q=0.4,en;q=0.6", Locale.ENGLISH),
        ("fr-FR,pt;q=0.5", Locale.PORTUGUESE),
        ("fr-FR,de;q=0.5", Locale.PORTUGUESE),
        ("en;q=abc,pt", Locale.PORTUGUESE),
    ],
)
def test_rn67_locale_comes_from_the_choice_or_the_browser(preference: str | None, expected: Locale):
    assert resolve_locale(preference) is expected


def test_rn64_rn68_integers_follow_the_locale():
    assert format_integer(1843, Locale.PORTUGUESE) == "1.843"
    assert format_integer(1843, Locale.ENGLISH) == "1,843"


def test_rn64_rn68_decimals_follow_the_locale():
    assert format_decimal(4.2, Locale.PORTUGUESE) == "4,2"
    assert format_decimal(1234.5, Locale.PORTUGUESE) == "1.234,5"
    assert format_decimal(1234.5, Locale.ENGLISH) == "1,234.5"


def test_dates_follow_the_locale():
    assert format_date(date(2026, 3, 4), Locale.PORTUGUESE) == "04/03/2026"
    assert format_date(date(2026, 3, 4), Locale.ENGLISH) == "2026-03-04"


def test_stars_use_half_symbol():
    assert format_stars(3.5) == "★★★½"
    assert format_stars(5.0) == "★★★★★"
    assert format_stars(0.5) == "½"


@pytest.mark.parametrize(
    ("minutes", "locale", "expected"),
    [
        (141, Locale.PORTUGUESE, "2h21"),
        (141, Locale.ENGLISH, "2h21m"),
        (120, Locale.PORTUGUESE, "2h00"),
        (45, Locale.ENGLISH, "45 min"),
    ],
)
def test_rn64_rn68_duration_format(minutes: int, locale: Locale, expected: str):
    assert format_duration(minutes, locale) == expected


def test_rn67_country_names_exist_in_both_languages():
    portuguese, english = load_messages(Locale.PORTUGUESE), load_messages(Locale.ENGLISH)

    assert portuguese.render("countries.SU") == "União Soviética"
    assert english.render("countries.SU") == "Soviet Union"
    assert portuguese.render("countries.HK") == english.render("countries.HK") == "Hong Kong"
