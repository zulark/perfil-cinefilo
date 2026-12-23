from dataclasses import replace

import pytest

from perfil_cinefilo.analysis.axes import AxisReading
from perfil_cinefilo.analysis.engine import build_profile
from perfil_cinefilo.analysis.metrics import Measurement
from perfil_cinefilo.analysis.population import Population, ShareDistribution
from perfil_cinefilo.analysis.portrait import build_portrait, library_fingerprint
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.library import Library
from perfil_cinefilo.domain.portrait import Portrait, Temperament
from support.libraries import analysis_config, cast, crew, film, genres, keywords, library

CONFIG = analysis_config()
CONFLICT = CONFIG.portrait.conflict
ABSENCE = CONFIG.portrait.absence
PEOPLE = CONFIG.people
KNOWN_VOTES = CONFIG.affection.known_from_votes
HORROR, COMEDY, ROMANCE, ANIMATION, DOCUMENTARY = 27, 35, 10749, 16, 99


def movie(movie_id: int, *names: str, genre_ids: tuple[int, ...] = (), **overrides: object) -> Film:
    defaults: dict[str, object] = {
        "keywords": keywords(*names),
        "genres": genres(*genre_ids),
        "vote_count": KNOWN_VOTES * 10,
        "release_date": "1990-01-01",
        "runtime": 100,
        "credits": {"cast": [], "crew": crew("Director", 50_000 + movie_id)},
    }
    return film(movie_id, **(defaults | overrides))


def slashers(total: int, first_id: int = 1) -> list[Film]:
    return [movie(first_id + index, "slasher", genre_ids=(HORROR,)) for index in range(total)]


def romances(total: int, first_id: int = 1_001) -> list[Film]:
    return [movie(first_id + index, "love triangle", genre_ids=(ROMANCE,)) for index in range(total)]


def common_population(**typical: float) -> Population:
    # Todo temperamento comum em 9% da estante, menos os que o teste trocar
    return Population(
        version="teste",
        profiles=100,
        metrics={},
        temperaments={
            temperament.value: ShareDistribution(typical.get(temperament.value, 0.09), 0.4, 100)
            for temperament in Temperament
        },
        traits={trait: ShareDistribution(0.05, 0.5, 100) for trait in CONFIG.traits.definitions},
    )


def portrait(
    films: list[Film],
    ratings: dict[int, float] | None = None,
    liked: set[int] | None = None,
    population: Population | None = None,
    readings: tuple[AxisReading, ...] = (),
) -> Portrait:
    return build_portrait(library(films, ratings, liked), CONFIG, readings, population)


def levels(subject: Portrait) -> dict[Temperament, float]:
    return {reading.temperament: reading.level for reading in subject.temperaments}


def axis_reading(axis: str, percentile: float | None) -> AxisReading:
    return AxisReading(axis, "metric", Measurement(1.0, 100), 10, percentile, None)


def test_rn47b_rn47c_temperaments_follow_the_radar_order_and_the_strongest_is_one():
    subject = portrait(slashers(30) + romances(10), population=common_population())

    assert [reading.temperament for reading in subject.temperaments] == list(Temperament)
    assert max(levels(subject).values()) == 1.0 == levels(subject)[Temperament.FEAR]
    assert all(0 <= level <= 1 for level in levels(subject).values())
    assert sum(reading.share for reading in subject.temperaments) == pytest.approx(1)
    fear = next(item for item in subject.temperaments if item.temperament is Temperament.FEAR)
    assert fear.film_count == 30


def test_rn47c_without_a_population_the_level_is_the_plain_share():
    subject = portrait(slashers(30) + romances(15))

    assert levels(subject)[Temperament.ROMANCE] == pytest.approx(0.5)
    assert subject.absent is None


def test_rn47c_the_level_measures_what_stands_out_from_the_common_share():
    films = slashers(60) + romances(40)
    common_fear = common_population(fear=0.6, romance=0.05)

    subject = portrait(films, population=common_fear)

    assert levels(subject)[Temperament.ROMANCE] == 1.0 > levels(subject)[Temperament.FEAR]


def test_rn47d_traits_are_backed_by_films_and_no_temperament_takes_them_all():
    settings = CONFIG.trait_presence
    names = ("slasher", "gore", "vampire", "zombie", "haunted house")
    films = [movie(index, *names, genre_ids=(HORROR,)) for index in range(1, 21)]
    few = [movie(500 + index, "samurai") for index in range(settings.minimum_films - 1)]

    subject = portrait(films + few + romances(10), population=common_population())

    fear = [trait for trait in subject.traits if trait.temperament is Temperament.FEAR]
    assert len(fear) == settings.maximum_per_temperament
    assert len(subject.traits) <= settings.maximum_traits
    assert "samurai" not in {trait.trait for trait in subject.traits}
    assert [trait.strength for trait in subject.traits] == sorted(
        (trait.strength for trait in subject.traits), reverse=True
    )
    openers = [trait.films[0].tmdb_id for trait in subject.traits]
    assert len(openers) == len(set(openers))


def test_rn47e_trait_films_are_the_most_loved_known_ones_from_varied_directors():
    same_director = {"cast": [], "crew": crew("Director", 7)}
    films = [
        movie(1, "slasher", genre_ids=(HORROR,), credits=same_director),
        movie(2, "slasher", genre_ids=(HORROR,), credits=same_director),
        movie(3, "slasher", genre_ids=(HORROR,)),
        movie(4, "slasher", genre_ids=(HORROR,), vote_count=1),
        movie(5, "slasher", genre_ids=(HORROR,), poster_path=None),
        *slashers(5, first_id=10),
    ]
    ratings = {1: 5.0, 2: 5.0, 3: 4.5, 4: 5.0, 5: 5.0} | {10 + index: 2.0 for index in range(5)}

    trait = next(item for item in portrait(films, ratings, liked={1}).traits if item.trait == "slashers")

    assert [item.tmdb_id for item in trait.films[:3]] == [1, 3, 2]
    assert {4, 5}.isdisjoint(item.tmdb_id for item in trait.films)
    assert trait.film_count == 10


def test_rn47f_conflict_shows_one_loved_film_from_each_side():
    films = slashers(40) + romances(30)
    both = movie(900, "slasher", "love triangle", genre_ids=(HORROR, ROMANCE))
    ratings = {900: 5.0, 3: 4.5, 1_003: 4.0}

    conflict = portrait([*films, both], ratings, population=common_population()).conflict

    assert conflict is not None
    assert (conflict.first.temperament, conflict.second.temperament) == (
        Temperament.FEAR,
        Temperament.ROMANCE,
    )
    assert (conflict.first.film.tmdb_id, conflict.second.film.tmdb_id) == (3, 1_003)
    for side in (conflict.first, conflict.second):
        assert 1 <= len(side.traits) <= CONFLICT.traits_each
        assert {trait.temperament for trait in side.traits} == {side.temperament}


def test_rn47f_there_is_no_conflict_without_two_clear_sides():
    population = common_population()
    disliked = {1_001 + index: 0.5 for index in range(30)}

    assert portrait(slashers(80), population=population).conflict is None
    assert portrait(slashers(20) + romances(15), population=population).conflict is None
    assert portrait(slashers(40) + romances(30), disliked, population=population).conflict is None


def test_rn47g_absence_needs_a_big_library_and_a_clear_gap():
    big = ABSENCE.minimum_films
    others = [
        movie(10_000 + index, genre_ids=(genre,))
        for index, genre in enumerate([28, 10749, 35, 878, 99, 80, 16, 18, 53] * (big // 9 + 1))
    ]
    youth = [movie(20_000 + index, "coming of age") for index in range(big // 10)]

    subject = portrait(others + youth, population=common_population())

    assert subject.absent is Temperament.FEAR
    assert portrait(others[: big // 2], population=common_population()).absent is None
    with_fear = others + youth + slashers(big // 10)
    assert portrait(with_fear, population=common_population()).absent is None


def test_rn47i_people_are_ranked_by_presence_then_by_the_persons_own_ratings():
    films = [
        movie(index, credits={"cast": [], "crew": crew("Director", 1 + index % 3)}) for index in range(1, 7)
    ]
    # Pessoas 1, 2 e 3 dirigem dois filmes cada; a 3 tem a melhor média
    ratings = {1: 3.0, 4: 3.0, 2: 5.0, 5: 5.0, 3: 2.0, 6: 2.0}

    directors = portrait(films, ratings).directors

    assert [presence.person.tmdb_id for presence in directors] == [3, 2, 1]
    assert all(presence.film_count == 2 for presence in directors)
    assert len(directors) <= PEOPLE.directors


def test_rn21_people_come_from_features_only():
    directed = {"cast": [], "crew": crew("Director", 7)}
    films = [movie(index, credits=directed, runtime=10) for index in range(1, 6)]
    films += [movie(index, credits={"cast": [], "crew": crew("Director", 8)}) for index in range(11, 13)]

    directors = portrait(films).directors

    assert [presence.person.tmdb_id for presence in directors] == [8]


def test_rn47i_credits_avoid_repeating_a_person_when_someone_else_is_close():
    def written_by(director: int, *writers: int) -> dict[str, object]:
        return {"cast": [], "crew": [*crew("Director", director), *crew("Screenplay", *writers)]}

    close = [movie(index, credits=written_by(1, 1, 2)) for index in range(1, 11)]
    far = [movie(index, credits=written_by(1, 1, *([2] if index < 4 else []))) for index in range(1, 11)]

    with_alternative = portrait(close).credits
    without_alternative = portrait(far).credits

    assert with_alternative.director is not None and with_alternative.director.person.tmdb_id == 1
    assert with_alternative.writer is not None and with_alternative.writer.person.tmdb_id == 2
    assert without_alternative.writer is not None and without_alternative.writer.person.tmdb_id == 1
    assert with_alternative.composer is None


def test_rn47i_cast_leaves_voices_out():
    voices = [
        movie(index, genre_ids=(ANIMATION,), credits={"cast": cast(1), "crew": []}) for index in range(1, 9)
    ]
    actors = [movie(index, credits={"cast": cast(2, 3), "crew": []}) for index in range(11, 14)]

    people = portrait(voices + actors).credits.cast

    assert [presence.person.tmdb_id for presence in people] == [2, 3]
    assert len(people) <= PEOPLE.cast


def test_rn47j_timeline_home_is_the_tallest_decade_and_highlights_span_decades():
    years = {1: 1931, 2: 1984, 3: 1985, 4: 1986, 5: 1994, 6: 2003, 7: 2012}
    films = [movie(movie_id, release_date=f"{year}-01-01") for movie_id, year in years.items()]
    short = movie(8, release_date="1900-01-01", runtime=2)
    ratings = {1: 4.0, 2: 5.0, 3: 4.5, 5: 4.5, 6: 1.0, 7: 1.0}

    timeline = portrait([*films, short], ratings).timeline

    assert timeline is not None
    assert timeline.home_decade == 1980
    assert timeline.oldest.tmdb_id == 1
    assert timeline.span_years == 2012 - 1931
    assert [film.tmdb_id for film in timeline.highlights] == [1, 2, 5]
    assert sum(presence.film_count for presence in timeline.decades) == len(films)
    assert [presence.decade for presence in timeline.decades] == [1930, 1980, 1990, 2000, 2010]


def test_rn47j_rn22_countries_count_whole_for_each_coproduction():
    films = [
        movie(1, origin_country=["FR", "BR"]),
        movie(2, origin_country=["FR"]),
        movie(3, origin_country=["JP"]),
    ]

    places = portrait(films).places

    assert places.country_count == 3
    assert [(country.code, country.film_count) for country in places.countries] == [
        ("FR", 2),
        ("BR", 1),
        ("JP", 1),
    ]


def test_rn47h_habits_are_the_strongest_poles_without_the_axes_that_judge():
    readings = (
        axis_reading("severity", 0.99),
        axis_reading("contrarian", 0.99),
        axis_reading("obscurity", 0.01),
        axis_reading("era", 0.05),
        axis_reading("patience", 0.98),
        axis_reading("passport", 0.55),
        axis_reading("loyalty", 0.95),
        axis_reading("adrenaline", 0.92),
        axis_reading("tenderness", None),
    )

    habits = portrait(slashers(5), readings=readings).habits

    assert [(habit.axis, habit.pole) for habit in habits] == [
        ("patience", "high"),
        ("era", "low"),
        ("loyalty", "high"),
    ]
    assert len(habits) == CONFIG.portrait.maximum_habits


def test_rn61_fingerprint_changes_only_with_films_and_ratings():
    films = slashers(5)
    subject = library(films, {1: 4.0, 2: 3.0})

    fingerprint = library_fingerprint(subject)

    assert fingerprint == library_fingerprint(replace(subject, username="outra_pessoa"))
    assert fingerprint == library_fingerprint(library(films[::-1], {2: 3.0, 1: 4.0}))
    assert fingerprint != library_fingerprint(library(films, {1: 4.5, 2: 3.0}))
    assert fingerprint != library_fingerprint(library(films[:4], {1: 4.0, 2: 3.0}))


def mixed_library() -> tuple[list[Film], dict[int, float], set[int]]:
    films = slashers(40) + romances(30)
    films += [
        movie(
            2_000 + index,
            "surrealism",
            "coming of age",
            release_date=f"{1950 + index}-01-01",
            origin_country=["FR", "JP"][index % 2 :],
            credits={
                "cast": cast(1 + index % 4, 9),
                "crew": [
                    *crew("Director", 1 + index % 5),
                    *crew("Screenplay", 1 + index % 5, 60 + index % 3),
                    *crew("Original Music Composer", 70 + index % 2),
                ],
            },
        )
        for index in range(40)
    ]
    ratings = {item.tmdb_id: 1 + (item.tmdb_id % 9) / 2 for item in films if item.tmdb_id % 3}
    return films, ratings, {item.tmdb_id for item in films if item.tmdb_id % 5 == 0}


def test_rn91_input_order_does_not_change_the_profile():
    films, ratings, liked = mixed_library()
    population = common_population()

    first = build_profile(library(films, ratings, liked), CONFIG, population)
    second = build_profile(library(films[::-1], dict(reversed(ratings.items())), liked), CONFIG, population)

    assert first.portrait == second.portrait
    assert first.selected == second.selected


def test_totals_count_every_film_and_a_small_library_still_gets_a_portrait():
    films = [*slashers(3), movie(50, runtime=20), movie(51, runtime=None)]

    subject = portrait(films)

    assert subject.film_count == 5
    assert subject.total_minutes == 320
    assert subject.conflict is None and subject.habits == ()


def test_an_empty_library_does_not_break_the_portrait():
    empty = Library("pessoa_teste", {}, {}, frozenset(), (), 0)

    subject = build_portrait(empty, CONFIG, (), common_population())

    assert subject.timeline is None
    assert subject.traits == () and subject.directors == ()
    assert subject.places.countries == ()
