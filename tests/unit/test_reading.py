import re
from dataclasses import replace
from itertools import combinations, product

import pytest

from perfil_cinefilo.domain.film import Gender
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.domain.portrait import Habit, Portrait, Temperament
from perfil_cinefilo.texts.bank import load_text_bank
from perfil_cinefilo.texts.portrait_text import PortraitText
from perfil_cinefilo.texts.reading import count_words, render_portrait
from support.portraits import portrait, presence, timeline, titled_film, trait

BANKS = {locale: load_text_bank(locale) for locale in Locale}
BOTH_LOCALES = pytest.mark.parametrize("locale", list(Locale))

SLASHERS = trait("slashers", Temperament.FEAR, 100)
VAMPIRES = trait("vampires", Temperament.FEAR, 110)
FORBIDDEN_LOVE = trait("forbidden_love", Temperament.ROMANCE, 120)
LOVE_STORIES = trait("love_stories", Temperament.ROMANCE, 130)
SURREALISM = trait("surrealism", Temperament.DISQUIET, 140)
FILM_NOIR = trait("film_noir", Temperament.CRIME, 150)
WESTERNS = trait("westerns", Temperament.ADRENALINE, 160)

FULL = portrait(
    traits=(SLASHERS, FORBIDDEN_LOVE, VAMPIRES, LOVE_STORIES, SURREALISM, FILM_NOIR),
    side_traits=((SLASHERS, VAMPIRES), (FORBIDDEN_LOVE, LOVE_STORIES)),
    absent=Temperament.REALITY,
    directors=(presence(200, "Wong Kar-wai"), presence(201, "Agnès Varda", 7, Gender.FEMALE)),
    cast=(presence(210, "Maggie Cheung", 10, Gender.FEMALE),),
    habits=(Habit("patience", "high", 0.8), Habit("era", "low", 0.7)),
    home=timeline(),
    countries=(("US", 400), ("FR", 90), ("JP", 60)),
    country_count=41,
)
BARE = portrait()


def whole(text: PortraitText) -> str:
    conflict = [text.conflict.text] if text.conflict else []
    scenes = [scene for scene in (text.directors, text.timeline, text.places) if scene]
    return "\n".join(
        [text.persona, text.tagline, *text.reading, text.verdict, *conflict, text.temperaments, *scenes]
    )


def italics(text: str) -> list[str]:
    return re.findall(r"\*([^*]+)\*", text.replace("**", ""))


def reading_words(text: PortraitText) -> int:
    return sum(count_words(paragraph) for paragraph in text.reading)


def assert_well_formed(text: PortraitText) -> None:
    assert 3 <= len(text.reading) <= 4
    assert 70 <= reading_words(text) <= 170, text.reading
    assert not re.search(r"[{}]|\s{2}| [,.;:?]", whole(text)), whole(text)
    films = italics("\n".join(text.reading))
    assert len(films) == len(set(films)), text.reading


@BOTH_LOCALES
def test_rn61_the_same_portrait_always_gives_the_same_text(locale: Locale):
    assert render_portrait(FULL, BANKS[locale]) == render_portrait(FULL, load_text_bank(locale))


@BOTH_LOCALES
def test_different_people_with_the_same_taste_get_different_readings(locale: Locale):
    texts = {
        render_portrait(replace(FULL, fingerprint=f"pessoa {index}"), BANKS[locale]).reading
        for index in range(30)
    }

    assert len(texts) >= 25


@BOTH_LOCALES
@pytest.mark.parametrize("fingerprint", [f"pessoa {index}" for index in range(12)])
def test_rn69a_a_full_portrait_reads_within_the_limits(locale: Locale, fingerprint: str):
    text = render_portrait(replace(FULL, fingerprint=fingerprint), BANKS[locale])

    assert_well_formed(text)
    assert text.conflict is not None and text.directors and text.timeline and text.places


@BOTH_LOCALES
def test_every_pair_of_temperaments_renders_in_both_orders(locale: Locale):
    bank = BANKS[locale]
    for first, second in combinations(Temperament, 2):
        ahead = render_portrait(portrait(first, second), bank)
        behind = render_portrait(portrait(second, first), bank)

        assert ahead.persona == behind.persona == bank.text(f"personas.pair.{first}.{second}.title")
        assert ahead.conflict is not None and behind.conflict is not None
        # Os rótulos seguem quem é mais forte; o texto do conflito vale nas duas ordens
        assert ahead.conflict.first_label == behind.conflict.second_label
        assert ahead.conflict.text == behind.conflict.text
        assert_well_formed(ahead)


@BOTH_LOCALES
@pytest.mark.parametrize("temperament", list(Temperament))
def test_a_portrait_without_conflict_uses_the_single_temperament(locale: Locale, temperament: Temperament):
    own_trait = trait("slashers", temperament, 100)

    for traits in ((), (own_trait,), (trait("slashers", temperament, 100, ("Alfa",)),)):
        text = render_portrait(portrait(temperament, None, traits=traits), BANKS[locale])
        assert text.persona == BANKS[locale].text(f"personas.solo.{temperament}.title")
        assert text.conflict is None
        assert_well_formed(text)


OPTIONAL_PARTS = {
    "traits": {"traits": (), "conflict": BARE.conflict},
    "absent": {"absent": None},
    "directors": {"directors": ()},
    "credits": {"credits": BARE.credits},
    "habits": {"habits": ()},
    "timeline": {"timeline": None},
    "places": {"places": BARE.places},
}


@BOTH_LOCALES
def test_rn69a_an_almost_empty_portrait_still_reaches_the_minimum(locale: Locale):
    for first, second in product(Temperament, (None, Temperament.ROMANCE)):
        if first is not second:
            for index in range(10):
                bare = portrait(first, second, fingerprint=str(index))
                assert_well_formed(render_portrait(bare, BANKS[locale]))


@BOTH_LOCALES
def test_rn69a_the_reading_works_with_any_combination_of_missing_parts(locale: Locale):
    for missing in product((False, True), repeat=len(OPTIONAL_PARTS)):
        changes = {}
        for is_missing, change in zip(missing, OPTIONAL_PARTS.values(), strict=True):
            changes |= change if is_missing else {}
        for fingerprint in ("pessoa 1", "pessoa 2", "pessoa 3"):
            assert_well_formed(
                render_portrait(replace(FULL, fingerprint=fingerprint, **changes), BANKS[locale])
            )


@BOTH_LOCALES
def test_very_long_titles_and_names_stay_within_the_limits(locale: Locale):
    long_title = "Dr. Fantástico ou: Como Aprendi a Parar de Me Preocupar e Amar a Bomba"
    long_traits = tuple(
        replace(
            item,
            films=tuple(titled_film(film.tmdb_id, f"{long_title} {film.tmdb_id}") for film in item.films),
        )
        for item in FULL.traits
    )
    stretched = replace(
        FULL,
        traits=long_traits,
        directors=(presence(200, "Apichatpong Weerasethakul de Nome Bem Comprido"),),
    )
    for index in range(12):
        assert_well_formed(render_portrait(replace(stretched, fingerprint=str(index)), BANKS[locale]))


def readings_of(base: Portrait, locale: Locale, size: int = 40) -> list[str]:
    return [
        "\n".join(render_portrait(replace(base, fingerprint=str(index)), BANKS[locale]).reading)
        for index in range(size)
    ]


def habit_texts(locale: Locale, habit: str) -> tuple[str, ...]:
    return BANKS[locale].variants[f"reading.habits.{habit}"]


@BOTH_LOCALES
@pytest.mark.parametrize("axis", ["contrarian", "obscurity", "severity"])
def test_axes_that_only_compare_or_judge_never_reach_the_reading(locale: Locale, axis: str):
    silent = replace(FULL, habits=(Habit(axis, "high", 1.0), Habit(axis, "low", 1.0)))
    without = replace(FULL, habits=())

    assert readings_of(silent, locale, 5) == readings_of(without, locale, 5)


@BOTH_LOCALES
def test_rn69b_a_habit_that_contradicts_the_portrait_is_left_out(locale: Locale):
    contradictions = {
        "tenderness.low": Habit("tenderness", "low", 1.0),
        "adrenaline.low": Habit("adrenaline", "low", 1.0),
        # Casa nos anos 80 não combina com "prefere estreia"
        "era.high": Habit("era", "high", 1.0),
        # E quem voltou nove vezes ao mesmo diretor não "nunca repete ninguém"
        "loyalty.low": Habit("loyalty", "low", 1.0),
    }
    for name, habit in contradictions.items():
        readings = readings_of(replace(FULL, habits=(habit,)), locale)
        assert not any(text in reading for text in habit_texts(locale, name) for reading in readings), name


@BOTH_LOCALES
def test_rn69a_the_reading_ends_with_what_the_person_avoids(locale: Locale):
    bank = BANKS[locale]
    endings = tuple(text.format(count=10) for text in bank.variants["temperaments.reality.absent"])

    for index in range(20):
        text = render_portrait(replace(FULL, fingerprint=str(index)), bank)
        assert text.reading[-1].endswith(endings)


@BOTH_LOCALES
def test_readings_do_not_all_have_the_same_rhythm(locale: Locale):
    bank = BANKS[locale]
    asides = bank.variants["temperaments.fear.aside"]
    readings = [render_portrait(replace(FULL, fingerprint=str(index)), bank).reading for index in range(60)]
    sizes = [sum(count_words(paragraph) for paragraph in reading) for reading in readings]

    assert {len(reading) for reading in readings} == {3, 4}
    assert min(sizes) <= 105 and max(sizes) >= 135
    # Às vezes um parágrafo é uma frase curta só
    assert 0.2 <= sum(any(text in asides for text in reading) for reading in readings) / 60 <= 0.8


@BOTH_LOCALES
def test_rn61a_a_count_of_one_is_never_written(locale: Locale):
    once = tuple(replace(item, film_count=1, films=item.films[:1]) for item in FULL.traits)
    single = replace(
        FULL, traits=once, temperaments=tuple(replace(item, film_count=1) for item in FULL.temperaments)
    )

    for index in range(40):
        text = render_portrait(replace(single, fingerprint=str(index)), BANKS[locale])
        assert not re.search(r"\b1 (filmes|movies)\b", whole(text)), whole(text)


@BOTH_LOCALES
def test_rn69c_the_verdict_comes_from_a_leading_trait(locale: Locale):
    bank = BANKS[locale]
    guesses = {guess for item in FULL.traits[:4] for guess in bank.variants[f"traits.{item.trait}.guesses"]}

    verdicts = {render_portrait(replace(FULL, fingerprint=str(index)), bank).verdict for index in range(40)}

    assert verdicts <= guesses
    assert len(verdicts) >= 5
    assert render_portrait(BARE, bank).verdict in bank.variants["temperaments.fear.guesses"]


@BOTH_LOCALES
def test_rn69b_a_home_decade_everybody_shares_is_not_worth_a_sentence(locale: Locale):
    def mentions(decade: int) -> int:
        base = replace(FULL, timeline=timeline(decade), habits=(), directors=())
        name = str(BANKS[locale].grammar.decade(decade))
        return sum(name in reading for reading in readings_of(base, locale))

    assert mentions(1980) > 0
    assert mentions(2010) == 0


@BOTH_LOCALES
def test_rn69b_people_with_few_films_are_not_worth_a_sentence(locale: Locale):
    passing = replace(FULL, directors=(presence(200, "Alguém de Passagem", count=2),))

    assert not any("Alguém de Passagem" in reading for reading in readings_of(passing, locale))
    assert render_portrait(passing, BANKS[locale]).directors is None


@BOTH_LOCALES
def test_rn69b_a_tie_between_directors_is_called_a_tie(locale: Locale):
    bank = BANKS[locale]
    tied = replace(FULL, directors=(presence(200, "Joana", 9), presence(201, "Marcos", 9)))

    text = render_portrait(tied, bank).directors

    expected = {
        template.format_map(
            {
                "director": bank.grammar.person(tied.directors[0].person),
                "second": bank.grammar.person(tied.directors[1].person),
                "count": bank.grammar.count(9),
            }
        )
        for template in bank.variants["scenes.directors.tied"]
    }
    assert text in expected


@BOTH_LOCALES
def test_rn69b_a_country_seen_a_few_times_is_only_a_stopover(locale: Locale):
    bank = BANKS[locale]
    base = portrait(countries=(("US", 90), ("JP", 3)), country_count=20)
    texts = {render_portrait(replace(base, fingerprint=str(index)), bank).places for index in range(30)}

    assert len(texts) == len(bank.variants["scenes.countries.brief"])


@BOTH_LOCALES
def test_directors_who_sign_the_same_films_do_not_compete(locale: Locale):
    first = presence(200, "Joel", 9)
    partner = replace(presence(201, "Ethan", 9), films=first.films)

    text = render_portrait(replace(FULL, directors=(first, partner)), BANKS[locale]).directors

    assert text and "Ethan" not in text


@BOTH_LOCALES
@pytest.mark.parametrize("decade", [1890, 1910, *range(1920, 2030, 10)])
@pytest.mark.parametrize("span", [30, 70, 120])
def test_every_home_decade_has_a_timeline_text(locale: Locale, decade: int, span: int):
    text = render_portrait(replace(FULL, timeline=timeline(decade, span)), BANKS[locale])

    assert text.timeline
    assert "{" not in text.timeline


@BOTH_LOCALES
@pytest.mark.parametrize(
    "countries", [(("US", 90),), (("US", 90), ("VU", 4)), (("FR", 90), ("US", 40)), (("PT", 3),)]
)
@pytest.mark.parametrize("count", [1, 8, 20, 60])
def test_places_work_for_any_country(locale: Locale, countries: tuple[tuple[str, int], ...], count: int):
    base = portrait(countries=countries, country_count=count)

    text = render_portrait(base, BANKS[locale])

    assert text.places
    assert "{" not in text.places


@BOTH_LOCALES
def test_rn69b_the_country_varies_among_the_most_watched_ones(locale: Locale):
    bank = BANKS[locale]
    base = portrait(countries=(("US", 90), ("GB", 40), ("JP", 30), ("FR", 5)), country_count=20)
    texts = [render_portrait(replace(base, fingerprint=str(index)), bank).places or "" for index in range(40)]

    british, japanese, french = (
        set(bank.variants[f"scenes.countries.{code}"]) for code in ("GB", "JP", "FR")
    )
    openings = {
        name: {template.split("{")[0] for template in templates if not template.startswith("{")}
        for name, templates in (("GB", british), ("JP", japanese), ("FR", french))
    }

    def cites(name: str) -> bool:
        return any(text.startswith(opening) for text in texts for opening in openings[name])

    assert cites("GB") and cites("JP")
    assert not cites("FR")
