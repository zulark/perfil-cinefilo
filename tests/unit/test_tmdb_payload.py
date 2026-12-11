from perfil_cinefilo.catalog.tmdb_payload import film_from_payload
from perfil_cinefilo.domain.film import Gender
from perfil_cinefilo.domain.locale import Locale
from support.tmdb_payloads import movie_payload


def test_maps_the_basic_fields():
    film = film_from_payload(movie_payload())

    assert film is not None
    assert film.tmdb_id == 1398
    assert film.original_title == "Сталкер"
    assert film.title_english == "Stalker"
    assert film.release_year == 1979
    assert film.runtime == 162
    assert film.genres == (878, 18)
    assert [keyword.name for keyword in film.keywords] == ["zone", "slow cinema"]
    assert [company.name for company in film.companies] == ["Mosfilm"]


def test_rn16_adult_films_are_left_out():
    assert film_from_payload(movie_payload(adult=True)) is None


def test_rn23_origin_country_wins_over_production_countries():
    payload = movie_payload(
        origin_country=["FR"],
        production_countries=[{"iso_3166_1": "DE"}, {"iso_3166_1": "FR"}],
    )
    film = film_from_payload(payload)

    assert film is not None
    assert film.countries == ("FR",)


def test_rn23_production_countries_are_the_fallback():
    film = film_from_payload(
        movie_payload(origin_country=[], production_countries=[{"iso_3166_1": "DE"}, {"iso_3166_1": "FR"}])
    )

    assert film is not None
    assert film.countries == ("DE", "FR")


def test_rn65_brazilian_title_is_preferred_and_follows_the_locale():
    film = film_from_payload(movie_payload())

    assert film is not None
    assert film.title(Locale.PORTUGUESE) == "Stalker (Brasil)"
    assert film.title(Locale.ENGLISH) == "Stalker"


def test_rn65_missing_translation_falls_back_to_the_original_title():
    film = film_from_payload(movie_payload(title="", translations={"translations": []}))

    assert film is not None
    assert film.title(Locale.PORTUGUESE) == "Сталкер"
    assert film.title(Locale.ENGLISH) == "Сталкер"


def test_crew_is_grouped_by_role_without_duplicates():
    film = film_from_payload(movie_payload())

    assert film is not None
    assert [person.name for person in film.directors] == ["Andrei Tarkovsky"]
    assert [person.name for person in film.cinematographers] == ["Alexander Knyazhinsky"]
    assert [person.name for person in film.composers] == ["Eduard Artemyev"]
    assert [person.name for person in film.writers] == ["Andrei Tarkovsky", "Arkady Strugatsky"]
    assert film.writers[1].gender is Gender.UNKNOWN


def test_cast_keeps_the_first_five_by_billing_order():
    film = film_from_payload(movie_payload())

    assert film is not None
    assert [person.name for person in film.cast] == [f"Ator {order}" for order in range(5)]


def test_glossary_feature_short_and_tv_movie():
    feature = film_from_payload(movie_payload(runtime=95))
    short = film_from_payload(movie_payload(runtime=14))
    unknown = film_from_payload(movie_payload(runtime=0))
    tv_movie = film_from_payload(movie_payload(genres=[{"id": 10770, "name": "TV Movie"}]))

    assert feature is not None and feature.is_feature and not feature.is_short
    assert short is not None and short.is_short and not short.is_feature
    assert unknown is not None and unknown.is_feature and unknown.runtime is None
    assert tv_movie is not None and not tv_movie.is_feature and not tv_movie.is_short


def test_missing_release_date_gives_no_year():
    film = film_from_payload(movie_payload(release_date=""))

    assert film is not None
    assert film.release_year is None


def test_actor_with_two_characters_appears_once_in_the_cast():
    cast = [
        {"id": 10, "name": "Atriz Dupla", "gender": 1, "order": 0, "character": "Gêmea A"},
        {"id": 10, "name": "Atriz Dupla", "gender": 1, "order": 1, "character": "Gêmea B"},
        {"id": 11, "name": "Outro Ator", "gender": 2, "order": 2},
    ]
    film = film_from_payload(movie_payload(credits={"cast": cast, "crew": []}))

    assert film is not None
    assert [person.name for person in film.cast] == ["Atriz Dupla", "Outro Ator"]


def test_repeated_genres_are_kept_once_in_their_first_position():
    payload = movie_payload(
        1398, genres=[{"id": 18, "name": "Drama"}, {"id": 878, "name": "Sci-Fi"}, {"id": 18, "name": "Drama"}]
    )

    film = film_from_payload(payload)

    assert film is not None
    assert film.genres == (18, 878)
