import statistics
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from perfil_cinefilo.analysis.context import AnalysisContext
from perfil_cinefilo.analysis.detectors.base import Detector, breadth, loved_first
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.finding import Finding, Theme


@dataclass(frozen=True, slots=True)
class RatedTrait:
    trait: str
    films: tuple[Film, ...]
    average: float
    # Diferença para a média da própria pessoa, em estrelas, encolhida pela amostra
    difference: float


def _rated_traits(context: AnalysisContext, name: str) -> list[RatedTrait]:
    rated = context.library.rated_features()
    if len(rated) < context.value(name, "minimum_rated"):
        return []
    overall = statistics.fmean(rating for _, rating in rated)
    by_trait: defaultdict[str, list[tuple[Film, float]]] = defaultdict(list)
    for film, rating in rated:
        for trait in context.tastes.by_film[film.tmdb_id].traits:
            by_trait[trait].append((film, rating))
    shrinkage = context.value(name, "shrinkage")
    traits: list[RatedTrait] = []
    for trait, items in sorted(by_trait.items()):
        if len(items) < context.value(name, "minimum_films"):
            continue
        average = statistics.fmean(rating for _, rating in items)
        traits.append(
            RatedTrait(
                trait=trait,
                films=tuple(film for film, _ in items),
                average=average,
                difference=(average - overall) * len(items) / (len(items) + shrinkage),
            )
        )
    return traits


def _loved_trait(context: AnalysisContext) -> RatedTrait | None:
    name = "trait_loved"
    best = max(
        _rated_traits(context, name), key=lambda item: (item.difference, len(item.films)), default=None
    )
    if best is None or best.difference < context.value(name, "minimum_difference"):
        return None
    return best


def trait_loved(context: AnalysisContext) -> Iterator[Finding]:
    loved = _loved_trait(context)
    if loved is not None:
        yield _rated_finding(context, "trait_loved", loved, loved.difference)


def trait_complaint(context: AnalysisContext) -> Iterator[Finding]:
    # A graça é insistir: a nota é baixa para a pessoa, e mesmo assim ela já voltou muitas vezes
    name = "trait_complaint"
    worst = min(
        _rated_traits(context, name), key=lambda item: (item.difference, -len(item.films)), default=None
    )
    if worst is not None and -worst.difference >= context.value(name, "minimum_difference"):
        yield _rated_finding(context, name, worst, -worst.difference)


def _rated_finding(context: AnalysisContext, name: str, item: RatedTrait, magnitude: float) -> Finding:
    return Finding(
        detector=name,
        theme=Theme.RATINGS,
        magnitude=magnitude,
        sample_size=len(item.films),
        slots={
            "trait": item.trait,
            "average": item.average,
            "count": len(item.films),
            "film": context.affection.favorite(item.films),
        },
        evidence=loved_first(context, item.films),
        cites_concrete=True,
    )


def trait_liked(context: AnalysisContext) -> Iterator[Finding]:
    name = "trait_liked"
    liked = [film for film in context.features if film.tmdb_id in context.library.liked]
    others = len(context.features) - len(liked)
    if len(liked) < context.value(name, "minimum_liked") or others < context.value(name, "minimum_liked"):
        return
    traits = {film.tmdb_id: context.tastes.by_film[film.tmdb_id].traits for film in context.features}
    among_liked = Counter(trait for film in liked for trait in traits[film.tmdb_id])
    # O traço que já ganhou nas notas não volta aqui
    loved = _loved_trait(context)
    shrinkage = context.value(name, "shrinkage")
    ratios: dict[str, float] = {}
    for trait, count in among_liked.items():
        if count < context.value(name, "minimum_films") or (loved is not None and loved.trait == trait):
            continue
        if count / len(liked) < context.value(name, "minimum_share"):
            continue
        total = context.tastes.trait_counts[trait]
        # As duas fatias são puxadas para a da estante inteira: um traço raro não vence por acaso
        expected = shrinkage * total / len(context.features)
        liked_share = (count + expected) / (len(liked) + shrinkage)
        ratios[trait] = liked_share / ((total - count + expected) / (others + shrinkage))
    if not ratios:
        return
    trait = min(ratios, key=lambda item: (-ratios[item], item))
    if ratios[trait] >= context.value(name, "minimum_ratio"):
        films = [film for film in liked if trait in traits[film.tmdb_id]]
        yield Finding(
            detector=name,
            theme=Theme.NICHE,
            magnitude=ratios[trait],
            sample_size=len(films),
            slots={"trait": trait, "count": len(films), "film": context.affection.favorite(films)},
            evidence=loved_first(context, films),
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


def short_films(context: AnalysisContext) -> Iterator[Finding]:
    name = "short_films"
    shorts = [film for _, film in sorted(context.library.films.items()) if film.is_short]
    size = breadth(len(shorts), len(context.library.films))
    if len(shorts) >= context.value(name, "minimum_films") and size >= context.value(name, "minimum_breadth"):
        yield Finding(
            detector=name,
            theme=Theme.HABITS,
            magnitude=size,
            sample_size=len(shorts),
            slots={"count": len(shorts), "film": context.affection.favorite(shorts)},
            evidence=loved_first(context, shorts),
            cites_concrete=True,
        )


def sequel_loyalty(context: AnalysisContext) -> Iterator[Finding]:
    name = "sequel_loyalty"
    if len(context.features) < context.value(name, "minimum_films"):
        return
    keywords = context.config.signals.sequel_keywords
    sequels = [
        film for film in context.features if any(keyword.name in keywords for keyword in film.keywords)
    ]
    share = len(sequels) / len(context.features)
    if sequels and share >= context.value(name, "minimum_share"):
        yield Finding(
            detector=name,
            theme=Theme.HABITS,
            magnitude=share,
            sample_size=len(context.features),
            slots={"count": len(sequels), "share": share, "film": context.affection.favorite(sequels)},
            evidence=loved_first(context, sequels),
            cites_concrete=True,
        )


DETECTORS: tuple[Detector, ...] = (
    Detector("trait_loved", Theme.RATINGS, trait_loved),
    Detector("trait_complaint", Theme.RATINGS, trait_complaint),
    Detector("trait_liked", Theme.NICHE, trait_liked),
    Detector("highbrow_lowbrow", Theme.PARADOXES, highbrow_lowbrow),
    Detector("short_films", Theme.HABITS, short_films),
    Detector("sequel_loyalty", Theme.HABITS, sequel_loyalty),
)
