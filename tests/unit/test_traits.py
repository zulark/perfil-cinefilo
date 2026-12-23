import tomllib
from dataclasses import replace

import pytest

from perfil_cinefilo.analysis.tastes import film_taste, read_tastes
from perfil_cinefilo.analysis.traits import TraitDefinition, build_trait_catalog
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.portrait import Temperament
from perfil_cinefilo.settings import TRAITS_CONFIG_PATH
from support.libraries import analysis_config, film, genres, keywords

CONFIG = analysis_config()
TRAITS = CONFIG.traits
DRAMA, COMEDY, HORROR, FANTASY, ANIMATION, WAR = 18, 35, 27, 14, 16, 10752


def tagged(movie_id: int, *names: str, genre_ids: tuple[int, ...] = (), **overrides: object) -> Film:
    return film(movie_id, keywords=keywords(*names), genres=genres(*genre_ids), **overrides)


def test_rn47_every_trait_can_be_recognised():
    assert len(TRAITS.definitions) == 87
    for trait, definition in TRAITS.definitions.items():
        assert definition.keywords or definition.genres, f"{trait} não tem keyword nem gênero"
        assert definition.weight > 0
        assert definition.keywords.isdisjoint(definition.exclude_keywords), trait


def test_rn47_every_temperament_has_traits():
    assert {definition.temperament for definition in TRAITS.definitions.values()} == set(Temperament)


def test_keywords_are_written_the_way_the_catalog_stores_them():
    with TRAITS_CONFIG_PATH.open("rb") as config_file:
        data = tomllib.load(config_file)
    for trait, settings in data.items():
        for key in ("keywords", "exclude_keywords"):
            names = settings.get(key, [])
            assert names == [name.lower() for name in names], trait
            assert len(names) == len(set(names)), trait


def test_unknown_settings_do_not_hide_in_the_traits_file():
    known = set(TraitDefinition.__dataclass_fields__) - {"identifier"}
    with TRAITS_CONFIG_PATH.open("rb") as config_file:
        data = tomllib.load(config_file)
    assert {key for settings in data.values() for key in settings} <= known


def test_rn47_a_keyword_gives_the_trait_and_counts_the_clues():
    assert TRAITS.traits_of(tagged(1, "slasher", genre_ids=(HORROR,)))["slashers"] == 1
    catalog = build_trait_catalog(
        [TraitDefinition("slashers", Temperament.FEAR, frozenset({"slasher", "masked killer"}))]
    )

    assert catalog.traits_of(tagged(1, "slasher", "masked killer", "summer camp")) == {"slashers": 2}
    assert catalog.traits_of(tagged(2, "summer camp")) == {}


def test_rn47_keyword_genres_and_exclusions_remove_false_positives():
    definition = TraitDefinition(
        "epic_fantasy",
        Temperament.OTHER_WORLDS,
        frozenset({"dragon"}),
        keyword_genres=frozenset({FANTASY}),
        exclude_keywords=frozenset({"parody"}),
    )
    catalog = build_trait_catalog([definition])

    assert catalog.traits_of(tagged(1, "dragon", genre_ids=(FANTASY,))) == {"epic_fantasy": 1}
    assert catalog.traits_of(tagged(2, "dragon", genre_ids=(DRAMA,))) == {}
    assert catalog.traits_of(tagged(3, "dragon", "parody", genre_ids=(FANTASY,))) == {}


def test_rn47_the_genre_path_respects_language_year_and_excluded_genres():
    definition = TraitDefinition(
        "anime",
        Temperament.ENCHANTMENT,
        frozenset(),
        genres=frozenset({ANIMATION}),
        exclude_genres=frozenset({WAR}),
        languages=frozenset({"ja"}),
        before_year=2000,
    )
    catalog = build_trait_catalog([definition])
    japanese = {"original_language": "ja", "release_date": "1988-01-01"}

    assert catalog.traits_of(tagged(1, genre_ids=(ANIMATION,), **japanese)) == {"anime": 1}
    assert catalog.traits_of(tagged(2, genre_ids=(ANIMATION, WAR), **japanese)) == {}
    assert (
        catalog.traits_of(tagged(3, genre_ids=(ANIMATION,), **(japanese | {"original_language": "en"}))) == {}
    )
    late = japanese | {"release_date": "2001-01-01"}
    assert catalog.traits_of(tagged(4, genre_ids=(ANIMATION,), **late)) == {}


def test_japanese_animation_is_anime_and_documentaries_come_from_the_genre():
    anime = TRAITS.traits_of(tagged(1, genre_ids=(ANIMATION,), original_language="ja"))
    documentary = TRAITS.traits_of(tagged(2, genre_ids=(99,)))

    assert "anime" in anime
    assert "documentaries" in documentary


def test_rn22_rn47a_a_film_is_split_between_its_temperaments():
    many = film_taste(tagged(1, "slasher", "gore", "vampire", "love triangle", genre_ids=(HORROR,)), CONFIG)
    single = film_taste(tagged(2, "slasher", genre_ids=(HORROR,)), CONFIG)

    assert sum(many.temperaments.values()) == pytest.approx(1)
    assert single.temperaments == {Temperament.FEAR: 1.0}
    assert many.temperaments[Temperament.FEAR] > many.temperaments[Temperament.ROMANCE] > 0


def test_rn47a_drama_only_counts_when_nothing_else_describes_the_film():
    drama_only = film_taste(tagged(1, genre_ids=(DRAMA,)), CONFIG)
    dramatic_comedy = film_taste(tagged(2, genre_ids=(DRAMA, COMEDY)), CONFIG)
    unknown = film_taste(tagged(3), CONFIG)

    assert drama_only.temperaments == {Temperament.MELANCHOLY: 1.0}
    assert dramatic_comedy.temperaments == {Temperament.IRONY: 1.0}
    assert unknown.temperaments == {}


def test_rn22_rn47b_shares_add_up_to_one_and_counts_stay_plain():
    films = [
        tagged(1, "slasher", "gore", "love triangle", genre_ids=(HORROR,)),
        tagged(2, "slasher", genre_ids=(HORROR,)),
        tagged(3, genre_ids=(COMEDY,)),
        tagged(4),
    ]

    tastes = read_tastes(films, CONFIG)

    assert sum(tastes.temperament_shares.values()) == pytest.approx(1)
    assert tastes.temperament_counts[Temperament.FEAR] == 2
    assert tastes.trait_counts["slashers"] == 2
    assert (tastes.feature_count, tastes.classified_count) == (4, 3)


def test_trait_weight_changes_the_split():
    heavier = {
        trait: replace(definition, weight=3.0) if trait == "slashers" else definition
        for trait, definition in TRAITS.definitions.items()
    }
    config = replace(CONFIG, traits=build_trait_catalog(heavier.values()))
    subject = tagged(1, "slasher", "love triangle", genre_ids=(HORROR,))

    assert (
        film_taste(subject, config).temperaments[Temperament.FEAR]
        > film_taste(subject, CONFIG).temperaments[Temperament.FEAR]
    )
