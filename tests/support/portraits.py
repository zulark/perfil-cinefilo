from collections.abc import Sequence

from perfil_cinefilo.domain.film import Film, Gender, Person
from perfil_cinefilo.domain.portrait import (
    Conflict,
    ConflictSide,
    CountryPresence,
    Credits,
    DecadePresence,
    Habit,
    PersonPresence,
    Places,
    Portrait,
    Temperament,
    TemperamentReading,
    Timeline,
    TraitReading,
)

NO_CREDITS = Credits(director=None, writer=None, cinematographer=None, composer=None, cast=())


def titled_film(movie_id: int, title: str, year: int = 1990) -> Film:
    return Film(
        tmdb_id=movie_id,
        original_title=title,
        title_portuguese=None,
        title_english=None,
        original_language="en",
        release_year=year,
        runtime=110,
        countries=("US",),
        genres=(),
        keywords=(),
        companies=(),
        directors=(),
        cinematographers=(),
        composers=(),
        writers=(),
        cast=(),
        vote_count=100,
        vote_average=None,
        popularity=None,
        poster_path=None,
    )


def presence(movie_id: int, name: str, count: int = 9, gender: Gender = Gender.MALE) -> PersonPresence:
    film = titled_film(movie_id, f"Filme de {name}")
    return PersonPresence(Person(movie_id, name, gender), count, (film,))


def trait(
    name: str, temperament: Temperament, first_id: int, titles: Sequence[str] = ("Alfa", "Beta", "Gama")
) -> TraitReading:
    films = tuple(titled_film(first_id + index, f"{title} {first_id}") for index, title in enumerate(titles))
    return TraitReading(name, temperament, film_count=20, share=0.1, strength=0.9, films=films)


def temperament_readings(*ranking: Temperament) -> tuple[TemperamentReading, ...]:
    # Quem vem em "ranking" fica no topo, em ordem; os outros ficam baixos, na ordem do radar
    levels = {temperament: 1.0 - 0.1 * index for index, temperament in enumerate(ranking)}
    return tuple(
        TemperamentReading(item, film_count=10, share=0.1, level=levels.get(item, 0.1))
        for item in Temperament
    )


def side(temperament: Temperament, movie_id: int, *traits: TraitReading) -> ConflictSide:
    return ConflictSide(temperament, traits, titled_film(movie_id, f"Conflito {movie_id}"))


def timeline(home_decade: int = 1980, span_years: int = 100) -> Timeline:
    return Timeline(
        decades=(DecadePresence(home_decade, 40),),
        span_years=span_years,
        home_decade=home_decade,
        oldest=titled_film(9001, "Viagem à Lua", 1902),
        highlights=(),
    )


def portrait(
    first: Temperament = Temperament.FEAR,
    second: Temperament | None = Temperament.ROMANCE,
    *,
    traits: tuple[TraitReading, ...] = (),
    side_traits: tuple[tuple[TraitReading, ...], tuple[TraitReading, ...]] = ((), ()),
    absent: Temperament | None = None,
    directors: tuple[PersonPresence, ...] = (),
    cast: tuple[PersonPresence, ...] = (),
    habits: tuple[Habit, ...] = (),
    home: Timeline | None = None,
    countries: tuple[tuple[str, int], ...] = (),
    country_count: int = 0,
    fingerprint: str = "impressao",
) -> Portrait:
    conflict = None
    if second is not None:
        conflict = Conflict(side(first, 8001, *side_traits[0]), side(second, 8002, *side_traits[1]))
    return Portrait(
        username="pessoa_teste",
        film_count=640,
        total_minutes=68_400,
        temperaments=temperament_readings(first, *([second] if second else [])),
        traits=traits,
        conflict=conflict,
        absent=absent,
        directors=directors,
        timeline=home,
        places=Places(country_count, tuple(CountryPresence(code, count) for code, count in countries)),
        credits=Credits(
            director=directors[0] if directors else None,
            writer=NO_CREDITS.writer,
            cinematographer=NO_CREDITS.cinematographer,
            composer=NO_CREDITS.composer,
            cast=cast,
        ),
        habits=habits,
        fingerprint=fingerprint,
    )
