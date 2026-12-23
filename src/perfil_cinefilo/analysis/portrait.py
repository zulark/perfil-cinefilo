import hashlib
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence

from perfil_cinefilo.analysis.axes import AxisReading
from perfil_cinefilo.analysis.breakdowns import decade_of, home_decade, oldest_of, presence_counts
from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.people import Presence, leading_presence
from perfil_cinefilo.analysis.population import Population
from perfil_cinefilo.analysis.presence import PresenceReading, read_presences
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.library import Library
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


def build_portrait(
    library: Library,
    config: AnalysisConfig,
    readings: Sequence[AxisReading],
    population: Population | None,
) -> Portrait:
    return portrait_of(AnalysisContext(library, config), readings, population)


def portrait_of(
    context: AnalysisContext, readings: Sequence[AxisReading], population: Population | None
) -> Portrait:
    library = context.library
    presences = _temperament_presences(context, population)
    traits = _TraitReader(context, population)
    temperaments = _temperament_readings(context, presences)
    return Portrait(
        username=library.username,
        film_count=len(library.films),
        total_minutes=sum(film.runtime or 0 for film in library.films.values()),
        temperaments=temperaments,
        traits=traits.shelf(),
        conflict=_conflict(context, temperaments, traits),
        absent=_absent(context, presences),
        directors=tuple(
            _person_presence(context, presence)
            for presence in context.directors[: context.config.people.directors]
            if presence.film_count >= context.config.people.minimum_films
        ),
        timeline=_timeline(context),
        places=_places(context),
        credits=_credits(context),
        habits=_habits(context, readings),
        fingerprint=library_fingerprint(library),
    )


def library_fingerprint(library: Library) -> str:
    # RN-61: pares (filme, nota) ordenados; a mesma entrada escolhe sempre as mesmas variantes de texto
    pairs = ";".join(f"{movie_id}:{library.ratings.get(movie_id, '')}" for movie_id in sorted(library.films))
    return hashlib.sha256(pairs.encode("utf-8")).hexdigest()


def _temperament_presences(
    context: AnalysisContext, population: Population | None
) -> dict[Temperament, PresenceReading]:
    tastes = context.tastes
    return read_presences(
        tastes.temperament_shares,
        tastes.classified_count,
        {Temperament(name): shares for name, shares in population.temperaments.items()} if population else {},
        context.config.temperaments.presence,
    )


def _temperament_readings(
    context: AnalysisContext, presences: Mapping[Temperament, PresenceReading]
) -> tuple[TemperamentReading, ...]:
    tastes = context.tastes
    return tuple(
        TemperamentReading(
            temperament=temperament,
            film_count=tastes.temperament_counts.get(temperament, 0),
            share=tastes.temperament_shares[temperament],
            level=presences[temperament].level,
        )
        for temperament in Temperament
    )


class _TraitReader:
    # Força de cada traço da pessoa e os filmes que o representam
    def __init__(self, context: AnalysisContext, population: Population | None) -> None:
        self._context = context
        self._settings = context.config.trait_presence
        self._films: defaultdict[str, list[Film]] = defaultdict(list)
        self._clues: defaultdict[str, dict[int, float]] = defaultdict(dict)
        for film in context.features:
            for trait, clues in context.tastes.by_film[film.tmdb_id].traits.items():
                self._films[trait].append(film)
                self._clues[trait][film.tmdb_id] = clues
        total = len(context.features)
        self._shares = {trait: len(films) / total for trait, films in self._films.items()}
        self._presences = read_presences(
            self._shares,
            total,
            population.traits if population else {},
            self._settings.presence,
            self._settings.presence_weight,
        )
        self._ranking = sorted(self._presences, key=lambda trait: (-self._presences[trait].level, trait))

    def shelf(self) -> tuple[TraitReading, ...]:
        # Os traços do retrato: fortes, com filmes que os sustentem e sem um temperamento ocupar tudo
        settings = self._settings
        per_temperament: Counter[Temperament] = Counter()
        chosen: list[TraitReading] = []
        openers: set[int] = set()
        for trait in self._ranking:
            temperament = self._temperament(trait)
            if len(self._films[trait]) < settings.minimum_films:
                continue
            if per_temperament[temperament] >= settings.maximum_per_temperament:
                continue
            reading = self._reading(trait, openers)
            chosen.append(reading)
            openers.add(reading.films[0].tmdb_id)
            per_temperament[temperament] += 1
            if len(chosen) == settings.maximum_traits:
                break
        return tuple(chosen)

    def strongest_of(self, temperament: Temperament, limit: int) -> tuple[TraitReading, ...]:
        own = [trait for trait in self._ranking if self._temperament(trait) is temperament]
        backed = [trait for trait in own if len(self._films[trait]) >= self._settings.minimum_films]
        openers: set[int] = set()
        chosen: list[TraitReading] = []
        for trait in (backed or own[:1])[:limit]:
            reading = self._reading(trait, openers)
            chosen.append(reading)
            openers.add(reading.films[0].tmdb_id)
        return tuple(chosen)

    def _temperament(self, trait: str) -> Temperament:
        return self._context.config.traits.definitions[trait].temperament

    def _reading(self, trait: str, openers: set[int]) -> TraitReading:
        films = self._context.affection.varied(
            self._films[trait], self._settings.films_each, self._clues[trait]
        )
        # O mesmo filme não abre dois traços: o primeiro ainda não usado passa para a frente
        opener = next((film for film in films if film.tmdb_id not in openers), films[0])
        return TraitReading(
            trait=trait,
            temperament=self._temperament(trait),
            film_count=len(self._films[trait]),
            share=self._shares[trait],
            strength=self._presences[trait].level,
            films=(opener, *(film for film in films if film is not opener)),
        )


def _conflict(
    context: AnalysisContext, temperaments: Sequence[TemperamentReading], traits: _TraitReader
) -> Conflict | None:
    settings = context.config.portrait.conflict
    # A ordem do radar desempata
    first, second = sorted(temperaments, key=lambda reading: -reading.level)[:2]
    if len(context.features) < settings.minimum_films or second.level < settings.minimum_level:
        return None
    first_side = _conflict_side(context, first.temperament, second.temperament, traits)
    second_side = _conflict_side(context, second.temperament, first.temperament, traits)
    return Conflict(first_side, second_side) if first_side and second_side else None


def _conflict_side(
    context: AnalysisContext, own: Temperament, other: Temperament, traits: _TraitReader
) -> ConflictSide | None:
    # O filme do lado precisa ser claramente de um temperamento, nada do outro, e a pessoa gostar dele
    settings, affection = context.config.portrait.conflict, context.affection
    strongest = traits.strongest_of(own, settings.traits_each)
    named = {reading.trait for reading in strongest}
    evidence: dict[int, float] = {}
    for film in context.features:
        taste = context.tastes.by_film[film.tmdb_id]
        if (
            taste.temperaments.get(own, 0.0) >= settings.own_weight
            and taste.temperaments.get(other, 0.0) <= settings.other_weight
            and film.poster_path is not None
            and affection.of(film) >= settings.minimum_affection
        ):
            evidence[film.tmdb_id] = sum(clues for trait, clues in taste.traits.items() if trait in named)
    # O texto põe o filme ao lado do traço: de preferência, um filme que tenha o traço citado
    representative = [movie_id for movie_id, clues in evidence.items() if clues] or list(evidence)
    if not representative or not strongest:
        return None
    films = [context.library.films[movie_id] for movie_id in representative]
    return ConflictSide(temperament=own, traits=strongest, film=affection.favorite(films, evidence))


def _absent(context: AnalysisContext, presences: Mapping[Temperament, PresenceReading]) -> Temperament | None:
    settings = context.config.portrait.absence
    if context.tastes.classified_count < settings.minimum_films:
        return None
    ratios = {
        temperament: reading.ratio for temperament, reading in presences.items() if reading.ratio is not None
    }
    if not ratios:
        return None
    lowest = min(ratios, key=lambda temperament: (ratios[temperament], temperament.value))
    return lowest if ratios[lowest] <= settings.maximum_ratio else None


def _person_presence(context: AnalysisContext, presence: Presence) -> PersonPresence:
    films = context.affection.ranked(presence.films)[: context.config.people.films_each]
    return PersonPresence(presence.person, presence.film_count, tuple(films))


def _credits(context: AnalysisContext) -> Credits:
    settings = context.config.people
    named: set[int] = set()

    def leading(presences: Sequence[Presence]) -> PersonPresence | None:
        presence = leading_presence(presences, named, settings)
        if presence is None:
            return None
        named.add(presence.person.tmdb_id)
        return _person_presence(context, presence)

    return Credits(
        director=leading(context.directors),
        writer=leading(context.writers),
        cinematographer=leading(context.cinematographers),
        composer=leading(context.composers),
        cast=tuple(
            _person_presence(context, presence)
            for presence in context.cast[: settings.cast]
            if presence.film_count >= settings.minimum_films
        ),
    )


def _timeline(context: AnalysisContext) -> Timeline | None:
    by_decade: defaultdict[int, list[Film]] = defaultdict(list)
    dated = [film for film in context.features if film.release_year is not None]
    for film in dated:
        by_decade[decade_of(film.release_year or 0)].append(film)
    if not dated:
        return None
    years = [film.release_year or 0 for film in dated]
    affection = context.affection
    favorites = [affection.favorite(films) for _, films in sorted(by_decade.items())]
    highlights = affection.ranked(favorites)[: context.config.portrait.highlights]
    return Timeline(
        decades=tuple(DecadePresence(decade, len(films)) for decade, films in sorted(by_decade.items())),
        span_years=max(years) - min(years),
        home_decade=home_decade({decade: len(films) for decade, films in by_decade.items()}),
        oldest=oldest_of(dated),
        highlights=tuple(sorted(highlights, key=lambda film: (film.release_year or 0, film.tmdb_id))),
    )


def _places(context: AnalysisContext) -> Places:
    # RN-22: presença, então a coprodução conta inteira para cada país
    counts = presence_counts(film.countries for film in context.features)
    ranking = sorted(counts, key=lambda code: (-counts[code], code))
    return Places(
        country_count=len(counts),
        countries=tuple(
            CountryPresence(code, counts[code]) for code in ranking[: context.config.portrait.countries]
        ),
    )


def _habits(context: AnalysisContext, readings: Sequence[AxisReading]) -> tuple[Habit, ...]:
    settings = context.config.portrait
    strong = [
        Habit(reading.axis, reading.pole.value, reading.strength)
        for reading in readings
        if reading.pole is not None
        and reading.strength is not None
        and reading.strength >= settings.habit_minimum_strength
        and reading.axis not in settings.habit_excluded_axes
    ]
    # RN-44: a ordenação é estável, então o empate segue a ordem fixa dos eixos
    return tuple(sorted(strong, key=lambda habit: -habit.strength)[: settings.maximum_habits])
