from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.portrait import Temperament


@dataclass(frozen=True, slots=True)
class TraitDefinition:
    identifier: str
    temperament: Temperament
    keywords: frozenset[str]
    genres: frozenset[int] = frozenset()
    keyword_genres: frozenset[int] = frozenset()
    exclude_keywords: frozenset[str] = frozenset()
    exclude_genres: frozenset[int] = frozenset()
    languages: frozenset[str] = frozenset()
    before_year: int | None = None
    weight: float = 1.0

    def matches_genres(self, film: Film, genres: frozenset[int]) -> bool:
        if not self.genres or not self.genres <= genres or self.exclude_genres & genres:
            return False
        if self.languages and film.original_language not in self.languages:
            return False
        return self.before_year is None or (
            film.release_year is not None and film.release_year < self.before_year
        )


@dataclass(frozen=True, slots=True)
class TraitCatalog:
    definitions: Mapping[str, TraitDefinition]
    # Índice invertido: um filme consulta só os traços das keywords que tem
    by_keyword: Mapping[str, tuple[TraitDefinition, ...]]
    by_genre: tuple[TraitDefinition, ...]

    def traits_of(self, film: Film) -> dict[str, int]:
        # Traço e quantas pistas o sustentam: mais keywords do traço, filme mais representativo
        keywords = {keyword.name for keyword in film.keywords}
        genres = frozenset(film.genres)
        found: defaultdict[str, int] = defaultdict(int)
        for keyword in keywords:
            for definition in self.by_keyword.get(keyword, ()):
                if not definition.keyword_genres or definition.keyword_genres & genres:
                    found[definition.identifier] += 1
        for definition in self.by_genre:
            if definition.matches_genres(film, genres):
                found[definition.identifier] += 1
        return {
            identifier: found[identifier]
            for identifier in sorted(found)
            if not self.definitions[identifier].exclude_keywords & keywords
        }


def build_trait_catalog(definitions: Iterable[TraitDefinition]) -> TraitCatalog:
    ordered = tuple(definitions)
    by_keyword: defaultdict[str, list[TraitDefinition]] = defaultdict(list)
    for definition in ordered:
        for keyword in definition.keywords:
            by_keyword[keyword].append(definition)
    return TraitCatalog(
        definitions={definition.identifier: definition for definition in ordered},
        by_keyword={keyword: tuple(matches) for keyword, matches in by_keyword.items()},
        by_genre=tuple(definition for definition in ordered if definition.genres),
    )


def parse_trait_catalog(data: Mapping[str, Mapping[str, Any]]) -> TraitCatalog:
    return build_trait_catalog(_trait_definition(trait, settings) for trait, settings in data.items())


def _trait_definition(trait: str, settings: Mapping[str, Any]) -> TraitDefinition:
    def names(key: str) -> frozenset[str]:
        values: Sequence[str] = settings.get(key, ())
        return frozenset(values)

    def numbers(key: str) -> frozenset[int]:
        values: Sequence[int] = settings.get(key, ())
        return frozenset(values)

    return TraitDefinition(
        identifier=trait,
        temperament=Temperament(settings["temperament"]),
        keywords=names("keywords"),
        genres=numbers("genres"),
        keyword_genres=numbers("keyword_genres"),
        exclude_keywords=names("exclude_keywords"),
        exclude_genres=numbers("exclude_genres"),
        languages=names("languages"),
        before_year=int(settings["before_year"]) if "before_year" in settings else None,
        weight=float(settings.get("weight", 1.0)),
    )
