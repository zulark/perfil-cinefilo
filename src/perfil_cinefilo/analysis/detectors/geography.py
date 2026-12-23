from collections import defaultdict
from collections.abc import Iterator
from itertools import chain, zip_longest

from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.detectors.base import Detector, breadth, loved_first
from perfil_cinefilo.analysis.movements import movements_of
from perfil_cinefilo.domain.film import Film, WikidataEntity
from perfil_cinefilo.domain.finding import Finding, Theme


def country_count(context: AnalysisContext) -> Iterator[Finding]:
    name = "country_count"
    features = context.features
    if len(features) < context.value(name, "minimum_films"):
        return
    countries = sorted({country for film in features for country in film.countries})
    distinct_breadth = breadth(len(countries), len(features))
    if distinct_breadth >= context.value(name, "minimum_breadth"):
        yield Finding(
            detector=name,
            theme=Theme.GEOGRAPHY,
            magnitude=distinct_breadth,
            sample_size=len(features),
            slots={"count": len(countries), "total": len(features)},
        )


def language_count(context: AnalysisContext) -> Iterator[Finding]:
    name = "language_count"
    features = context.features
    if len(features) < context.value(name, "minimum_films"):
        return
    languages = sorted({film.original_language for film in features if film.original_language})
    distinct_breadth = breadth(len(languages), len(features))
    if distinct_breadth >= context.value(name, "minimum_breadth"):
        yield Finding(
            detector=name,
            theme=Theme.GEOGRAPHY,
            magnitude=distinct_breadth,
            sample_size=len(features),
            slots={"count": len(languages), "total": len(features)},
        )


def country_affair(context: AnalysisContext) -> Iterator[Finding]:
    # Estados Unidos e Reino Unido chegam sozinhos; caso é com quem a pessoa foi procurar
    name = "country_affair"
    located = [film for film in context.features if film.countries]
    if len(located) < context.value(name, "minimum_films"):
        return
    by_country: defaultdict[str, list[Film]] = defaultdict(list)
    for film in located:
        for country in set(film.countries) - context.config.signals.default_countries:
            by_country[country].append(film)
    if not by_country:
        return
    country = min(by_country, key=lambda code: (-len(by_country[code]), code))
    films = by_country[country]
    share = len(films) / len(located)
    if share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.GEOGRAPHY,
            magnitude=share,
            sample_size=len(located),
            slots={
                "country": country,
                "share": share,
                "count": len(films),
                "film": context.affection.favorite(films),
            },
            evidence=loved_first(context, films),
            cites_concrete=True,
        )


def animation_abroad(context: AnalysisContext) -> Iterator[Finding]:
    name = "animation_abroad"
    signals = context.config.signals
    animations = [
        film for film in context.features if signals.animation_genre in film.genres and film.countries
    ]
    if len(animations) < context.value(name, "minimum_films"):
        return
    abroad = [film for film in animations if not signals.default_countries & set(film.countries)]
    share = len(abroad) / len(animations)
    if abroad and share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.NICHE,
            magnitude=share,
            sample_size=len(animations),
            slots={"share": share, "count": len(abroad), "film": context.affection.favorite(abroad)},
            evidence=loved_first(context, abroad),
            cites_concrete=True,
        )


def movement_passport(context: AnalysisContext) -> Iterator[Finding]:
    name = "movement_passport"
    features = context.features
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
    distinct_breadth = breadth(len(qualifying), len(features))
    if len(qualifying) >= context.value(name, "minimum_movements") and distinct_breadth >= context.value(
        name, "minimum_breadth"
    ):
        first, second, *others = (loved_first(context, by_movement[qid]) for qid in qualifying)
        # Os dois movimentos citados vêm antes e alternados: são eles que viram pôster no cartaz
        named = (movie_id for pair in zip_longest(first, second) for movie_id in pair if movie_id is not None)
        films = tuple(dict.fromkeys(chain(named, *others)))
        yield Finding(
            detector=name,
            theme=Theme.MOVEMENTS,
            magnitude=distinct_breadth,
            sample_size=len(films),
            slots={"count": len(qualifying), "first": labels[qualifying[0]], "second": labels[qualifying[1]]},
            evidence=films,
            cites_concrete=True,
        )


DETECTORS: tuple[Detector, ...] = (
    Detector("country_count", Theme.GEOGRAPHY, country_count),
    Detector("language_count", Theme.GEOGRAPHY, language_count),
    Detector("country_affair", Theme.GEOGRAPHY, country_affair),
    Detector("animation_abroad", Theme.NICHE, animation_abroad),
    Detector("movement_passport", Theme.MOVEMENTS, movement_passport),
)
