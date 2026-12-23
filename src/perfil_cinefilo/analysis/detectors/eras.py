from collections import defaultdict
from collections.abc import Iterator

from perfil_cinefilo.analysis.breakdowns import decade_of, home_decade, oldest_of
from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.detectors.base import Detector, loved_first
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.finding import Finding, Theme


def oldest_film(context: AnalysisContext) -> Iterator[Finding]:
    # Só longas: metade da amostra tem um curta dos Lumière, o que não diz nada sobre a pessoa
    name = "oldest_film"
    dated = [film for film in context.features if film.release_year is not None]
    if not dated:
        return
    film = oldest_of(dated)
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
    dated = [film for film in context.features if film.release_year is not None]
    silent = [film for film in dated if (film.release_year or 0) < context.value(name, "before_year")]
    share = len(silent) / len(dated) if dated else 0.0
    if len(silent) >= context.value(name, "minimum_films") and share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.TIME,
            magnitude=share,
            sample_size=len(dated),
            slots={"count": len(silent), "film": context.affection.favorite(silent)},
            evidence=loved_first(context, silent),
            cites_concrete=True,
        )


def longest_film(context: AnalysisContext) -> Iterator[Finding]:
    name = "longest_film"
    timed = [film for film in context.features if film.runtime]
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


def _by_decade(context: AnalysisContext) -> dict[int, list[Film]]:
    by_decade: defaultdict[int, list[Film]] = defaultdict(list)
    for film in context.features:
        if film.release_year is not None:
            by_decade[decade_of(film.release_year)].append(film)
    return dict(by_decade)


def decade_home(context: AnalysisContext) -> Iterator[Finding]:
    # Quase todo mundo mora nas décadas de agora; só vira assunto quando a casa é mais antiga
    name = "decade_home"
    by_decade, reference = _by_decade(context), context.library.reference_year()
    dated = sum(len(films) for films in by_decade.values())
    if reference is None or dated < context.value(name, "minimum_films"):
        return
    home = home_decade({decade: len(films) for decade, films in by_decade.items()})
    if home <= decade_of(reference) - 10 * context.value(name, "recent_decades"):
        films = by_decade[home]
        yield Finding(
            detector=name,
            theme=Theme.TIME,
            magnitude=len(films) / dated,
            sample_size=dated,
            slots={
                "decade": home,
                "share": len(films) / dated,
                "count": len(films),
                "film": context.affection.favorite(films),
            },
            evidence=loved_first(context, films),
            cites_concrete=True,
        )


def decade_gap(context: AnalysisContext) -> Iterator[Finding]:
    # O buraco mais recente numa estante que chega antes dele ou que já teve tempo de chegar
    name = "decade_gap"
    by_decade = _by_decade(context)
    dated = sum(len(films) for films in by_decade.values())
    if dated < context.value(name, "minimum_films"):
        return
    earliest = round(context.value(name, "earliest_decade"))
    gap = max(
        (decade for decade in range(earliest, max(by_decade), 10) if decade not in by_decade), default=None
    )
    if gap is not None:
        yield Finding(
            detector=name,
            theme=Theme.TIME,
            magnitude=(gap - earliest) / 10 + 1,
            sample_size=dated,
            slots={"decade": gap, "total": dated},
        )


DETECTORS: tuple[Detector, ...] = (
    Detector("oldest_film", Theme.TIME, oldest_film),
    Detector("silent_era", Theme.TIME, silent_era),
    Detector("longest_film", Theme.TIME, longest_film),
    Detector("decade_home", Theme.TIME, decade_home),
    Detector("decade_gap", Theme.TIME, decade_gap),
)
