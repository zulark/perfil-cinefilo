import math
import statistics
from collections import defaultdict
from collections.abc import Iterator

from perfil_cinefilo.analysis.detectors.base import AnalysisContext, Detector
from perfil_cinefilo.analysis.movements import movements_of
from perfil_cinefilo.domain.film import Film, Gender, Person, WikidataEntity
from perfil_cinefilo.domain.finding import Finding, Theme

# Primeiro lote (RN-58a): só biblioteca, TMDB e Wikidata, com limiares absolutos


def _rated_by_director(context: AnalysisContext) -> dict[Person, list[tuple[Film, float]]]:
    by_director: defaultdict[Person, list[tuple[Film, float]]] = defaultdict(list)
    for film, rating in context.library.rated_features():
        for person in dict.fromkeys(film.directors):
            by_director[person].append((film, rating))
    return dict(by_director)


def _settled_features(context: AnalysisContext) -> list[Film]:
    # RN-41a: as estreias ainda juntam votos; detectores de votos também as ignoram
    reference = context.library.reference_year()
    cutoff = None if reference is None else reference - context.config.obscurity_exclude_recent_years + 1
    return [
        film
        for film in context.library.feature_films()
        if cutoff is None or film.release_year is None or film.release_year < cutoff
    ]


def _breadth(distinct: int, features: int) -> float:
    # Amplitude que não cresce só com o tamanho da biblioteca: distintos sobre a raiz do total
    return distinct / math.sqrt(features) if features else 0.0


def director_never_disappoints(context: AnalysisContext) -> Iterator[Finding]:
    name = "director_never_disappoints"
    minimum_films, minimum_rating = (
        context.value(name, "minimum_films"),
        context.value(name, "minimum_rating"),
    )
    for person, rated in sorted(_rated_by_director(context).items(), key=lambda item: item[0].tmdb_id):
        ratings = [rating for _, rating in rated]
        if len(rated) >= minimum_films and min(ratings) >= minimum_rating:
            yield Finding(
                detector=name,
                theme=Theme.AUTHORS,
                magnitude=len(rated),
                sample_size=len(rated),
                slots={"director": person, "count": len(rated), "lowest": min(ratings)},
                evidence=tuple(film.tmdb_id for film, _ in rated),
                cites_concrete=True,
            )


def director_grudge(context: AnalysisContext) -> Iterator[Finding]:
    name = "director_grudge"
    minimum_films, maximum_average = (
        context.value(name, "minimum_films"),
        context.value(name, "maximum_average"),
    )
    for person, rated in sorted(_rated_by_director(context).items(), key=lambda item: item[0].tmdb_id):
        average = statistics.fmean(rating for _, rating in rated)
        if len(rated) >= minimum_films and average <= maximum_average:
            yield Finding(
                detector=name,
                theme=Theme.AUTHORS,
                magnitude=len(rated) * (3 - average),
                sample_size=len(rated),
                slots={"director": person, "count": len(rated), "average": average},
                evidence=tuple(film.tmdb_id for film, _ in rated),
                cites_concrete=True,
            )


def women_directors(context: AnalysisContext) -> Iterator[Finding]:
    name = "women_directors"
    features = [film for film in context.library.feature_films() if film.directors]
    if len(features) < context.value(name, "minimum_films"):
        return
    directed = [film for film in features if any(person.gender is Gender.FEMALE for person in film.directors)]
    share = len(directed) / len(features)
    if share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.AUTHORS,
            magnitude=share,
            sample_size=len(features),
            slots={"share": share, "count": len(directed), "total": len(features)},
            evidence=tuple(film.tmdb_id for film in directed),
        )


def hidden_treasure(context: AnalysisContext) -> Iterator[Finding]:
    # Proporção das notas, não contagem: quem dá muitas notas não pode ganhar só por volume.
    # Cita o tesouro mais votado: entre os quase sem votos, um homônimo casado errado é mais provável
    name = "hidden_treasure"
    settled = {film.tmdb_id for film in _settled_features(context)}
    rated = [(film, rating) for film, rating in context.library.rated_features() if film.tmdb_id in settled]
    treasures = [
        film
        for film, rating in rated
        if rating >= context.value(name, "minimum_rating")
        and film.vote_count < context.value(name, "maximum_votes")
    ]
    share = len(treasures) / len(rated) if rated else 0.0
    if len(treasures) >= context.value(name, "minimum_films") and share >= context.value(
        name, "minimum_share"
    ):
        film = max(treasures, key=lambda item: (item.vote_count, -item.tmdb_id))
        yield Finding(
            detector=name,
            theme=Theme.B_SIDE,
            magnitude=share,
            sample_size=len(rated),
            slots={
                "film": film,
                "votes": film.vote_count,
                "rating": context.library.ratings[film.tmdb_id],
                "count": len(treasures),
            },
            evidence=tuple(item.tmdb_id for item in treasures),
            cites_concrete=True,
        )


def obscure_share(context: AnalysisContext) -> Iterator[Finding]:
    name = "obscure_share"
    features = _settled_features(context)
    if len(features) < context.value(name, "minimum_films"):
        return
    obscure = [film for film in features if film.vote_count < context.value(name, "maximum_votes")]
    share = len(obscure) / len(features)
    if share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.B_SIDE,
            magnitude=share,
            sample_size=len(features),
            slots={"share": share, "count": len(obscure), "total": len(features)},
            evidence=tuple(film.tmdb_id for film in obscure),
        )


def _world_differences(context: AnalysisContext, minimum_votes: float) -> list[tuple[Film, float, float]]:
    # RN-24 e RN-25: nota da pessoa em escala 1-10 contra a nota do mundo
    return [
        (film, rating * 2 - film.vote_average, rating)
        for film, rating in context.library.rated_features()
        if film.vote_average is not None
        and film.vote_count >= max(minimum_votes, context.config.world_rating_minimum_votes)
    ]


def personal_canon(context: AnalysisContext) -> Iterator[Finding]:
    name = "personal_canon"
    candidates = _world_differences(context, context.value(name, "minimum_votes"))
    if not candidates:
        return
    film, difference, rating = max(candidates, key=lambda item: (item[1], -item[0].tmdb_id))
    if difference >= context.value(name, "minimum_difference"):
        yield Finding(
            detector=name,
            theme=Theme.RATINGS,
            magnitude=difference,
            sample_size=len(candidates),
            slots={"film": film, "rating": rating, "world": film.vote_average or 0.0},
            evidence=(film.tmdb_id,),
            cites_concrete=True,
        )


def personal_heresy(context: AnalysisContext) -> Iterator[Finding]:
    name = "personal_heresy"
    candidates = [
        item
        for item in _world_differences(context, context.value(name, "minimum_votes"))
        if (item[0].vote_average or 0) >= context.value(name, "minimum_world_rating")
    ]
    if not candidates:
        return
    film, difference, rating = min(candidates, key=lambda item: (item[1], item[0].tmdb_id))
    if -difference >= context.value(name, "minimum_difference"):
        yield Finding(
            detector=name,
            theme=Theme.RATINGS,
            magnitude=-difference,
            sample_size=len(context.library.rated_features()),
            slots={"film": film, "rating": rating, "world": film.vote_average or 0.0},
            evidence=(film.tmdb_id,),
            cites_concrete=True,
        )


def country_count(context: AnalysisContext) -> Iterator[Finding]:
    name = "country_count"
    features = context.library.feature_films()
    if len(features) < context.value(name, "minimum_films"):
        return
    countries = sorted({country for film in features for country in film.countries})
    breadth = _breadth(len(countries), len(features))
    if breadth >= context.value(name, "minimum_breadth"):
        yield Finding(
            detector=name,
            theme=Theme.GEOGRAPHY,
            magnitude=breadth,
            sample_size=len(features),
            slots={"count": len(countries), "total": len(features)},
        )


def language_count(context: AnalysisContext) -> Iterator[Finding]:
    name = "language_count"
    features = context.library.feature_films()
    if len(features) < context.value(name, "minimum_films"):
        return
    languages = sorted({film.original_language for film in features if film.original_language})
    breadth = _breadth(len(languages), len(features))
    if breadth >= context.value(name, "minimum_breadth"):
        yield Finding(
            detector=name,
            theme=Theme.GEOGRAPHY,
            magnitude=breadth,
            sample_size=len(features),
            slots={"count": len(languages), "total": len(features)},
        )


def oldest_film(context: AnalysisContext) -> Iterator[Finding]:
    # Só longas: metade da amostra tem um curta dos Lumière, o que não diz nada sobre a pessoa
    name = "oldest_film"
    dated = [film for film in context.library.feature_films() if film.release_year is not None]
    if not dated:
        return
    film = min(dated, key=lambda item: (item.release_year or 0, item.tmdb_id))
    year = film.release_year or 0
    before = context.value(name, "before_year")
    if year < before:
        yield Finding(
            detector=name,
            theme=Theme.TIME,
            magnitude=before - year,
            sample_size=len(dated),
            slots={"film": film, "year": year},
            evidence=(film.tmdb_id,),
            cites_concrete=True,
        )


def silent_era(context: AnalysisContext) -> Iterator[Finding]:
    name = "silent_era"
    dated = [film for film in context.library.feature_films() if film.release_year is not None]
    silent = sorted(
        (film for film in dated if (film.release_year or 0) < context.value(name, "before_year")),
        key=lambda item: (item.release_year or 0, item.tmdb_id),
    )
    share = len(silent) / len(dated) if dated else 0.0
    if len(silent) >= context.value(name, "minimum_films") and share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.TIME,
            magnitude=share,
            sample_size=len(dated),
            slots={"count": len(silent), "film": silent[0]},
            evidence=tuple(film.tmdb_id for film in silent),
            cites_concrete=True,
        )


def longest_film(context: AnalysisContext) -> Iterator[Finding]:
    name = "longest_film"
    timed = [film for film in context.library.feature_films() if film.runtime]
    if not timed:
        return
    film = max(timed, key=lambda item: (item.runtime or 0, -item.tmdb_id))
    if (film.runtime or 0) >= context.value(name, "minimum_runtime"):
        yield Finding(
            detector=name,
            theme=Theme.TIME,
            magnitude=film.runtime or 0,
            sample_size=len(timed),
            slots={"film": film, "runtime": film.runtime or 0},
            evidence=(film.tmdb_id,),
            cites_concrete=True,
        )


def movement_passport(context: AnalysisContext) -> Iterator[Finding]:
    name = "movement_passport"
    features = context.library.feature_films()
    if len(features) < context.value(name, "minimum_films"):
        return
    by_movement: defaultdict[str, list[Film]] = defaultdict(list)
    labels: dict[str, WikidataEntity] = {}
    for film in features:
        for entity in movements_of(film, context.config.movement_rule):
            by_movement[entity.qid].append(film)
            labels[entity.qid] = entity
    qualifying = sorted(
        (
            qid
            for qid, films in by_movement.items()
            if len(films) >= context.value(name, "minimum_films_each")
        ),
        key=lambda qid: (-len(by_movement[qid]), qid),
    )
    breadth = _breadth(len(qualifying), len(features))
    if len(qualifying) >= context.value(name, "minimum_movements") and breadth >= context.value(
        name, "minimum_breadth"
    ):
        films = {film.tmdb_id for qid in qualifying for film in by_movement[qid]}
        yield Finding(
            detector=name,
            theme=Theme.MOVEMENTS,
            magnitude=breadth,
            sample_size=len(films),
            slots={"count": len(qualifying), "first": labels[qualifying[0]], "second": labels[qualifying[1]]},
            evidence=tuple(sorted(films)),
            cites_concrete=True,
        )


def highbrow_lowbrow(context: AnalysisContext) -> Iterator[Finding]:
    name = "highbrow_lowbrow"
    canon = context.config.canon
    top = [
        film
        for film, rating in context.library.rated_features()
        if rating >= context.value(name, "top_rating")
    ]

    def is_canon(film: Film) -> bool:
        awarded = any(award.qid in canon.awards for award in film.awards)
        acclaimed = (
            film.vote_average is not None
            and film.vote_average >= canon.world_rating
            and context.config.world_rating_minimum_votes <= film.vote_count < canon.maximum_votes
        )
        return awarded or acclaimed

    def is_lowbrow(film: Film) -> bool:
        return (
            film.vote_average is not None
            and film.vote_average < context.value(name, "lowbrow_world_rating")
            and film.vote_count >= context.value(name, "lowbrow_minimum_votes")
        )

    highbrow = sorted(
        (film for film in top if is_canon(film)), key=lambda item: (-(item.vote_average or 0), item.tmdb_id)
    )
    lowbrow = sorted(
        (film for film in top if is_lowbrow(film)), key=lambda item: (item.vote_average or 0, item.tmdb_id)
    )
    if highbrow and lowbrow:
        high, low = highbrow[0], lowbrow[0]
        yield Finding(
            detector=name,
            theme=Theme.PARADOXES,
            magnitude=(high.vote_average or 0) - (low.vote_average or 0),
            sample_size=len(top),
            slots={"highbrow": high, "lowbrow": low},
            evidence=(high.tmdb_id, low.tmdb_id),
            cites_concrete=True,
        )


DETECTORS: tuple[Detector, ...] = (
    Detector("director_never_disappoints", Theme.AUTHORS, director_never_disappoints),
    Detector("director_grudge", Theme.AUTHORS, director_grudge),
    Detector("women_directors", Theme.AUTHORS, women_directors),
    Detector("hidden_treasure", Theme.B_SIDE, hidden_treasure),
    Detector("obscure_share", Theme.B_SIDE, obscure_share),
    Detector("personal_canon", Theme.RATINGS, personal_canon),
    Detector("personal_heresy", Theme.RATINGS, personal_heresy),
    Detector("country_count", Theme.GEOGRAPHY, country_count),
    Detector("language_count", Theme.GEOGRAPHY, language_count),
    Detector("oldest_film", Theme.TIME, oldest_film),
    Detector("silent_era", Theme.TIME, silent_era),
    Detector("longest_film", Theme.TIME, longest_film),
    Detector("movement_passport", Theme.MOVEMENTS, movement_passport),
    Detector("highbrow_lowbrow", Theme.PARADOXES, highbrow_lowbrow),
)
