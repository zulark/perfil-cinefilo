from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from perfil_cinefilo.analysis.config import AffectionSettings
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.library import Library

NO_EVIDENCE: Mapping[int, float] = {}


@dataclass(frozen=True, slots=True)
class Affection:
    # O quanto a pessoa ama cada filme, para escolher quais citar
    ratings: Mapping[int, float]
    liked: frozenset[int]
    settings: AffectionSettings = field(repr=False)

    def of(self, film: Film) -> float:
        rating = self.ratings.get(film.tmdb_id)
        liked = film.tmdb_id in self.liked
        if rating is not None:
            return rating + self.settings.liked_bonus * liked
        return self.settings.liked_without_rating if liked else self.settings.seen_without_rating

    def is_known(self, film: Film) -> bool:
        # Citar um filme sem pôster ou que a própria pessoa mal lembra não ajuda ninguém
        return film.poster_path is not None and film.vote_count >= self.settings.known_from_votes

    def ranked(self, films: Iterable[Film], evidence: Mapping[int, float] = NO_EVIDENCE) -> list[Film]:
        # Entre filmes igualmente amados, vence o que mais representa o assunto, depois o mais conhecido
        return sorted(
            films,
            key=lambda film: (
                not self.is_known(film),
                -self.of(film),
                -evidence.get(film.tmdb_id, 0.0),
                -film.vote_count,
                film.tmdb_id,
            ),
        )

    def favorite(self, films: Iterable[Film], evidence: Mapping[int, float] = NO_EVIDENCE) -> Film:
        return self.ranked(films, evidence)[0]

    def varied(
        self, films: Iterable[Film], limit: int, evidence: Mapping[int, float] = NO_EVIDENCE
    ) -> tuple[Film, ...]:
        # Diretor repetido só fica se trocá-lo custar um filme bem menos amado
        remaining = self.ranked(films, evidence)
        chosen: list[Film] = []
        directors: set[int] = set()
        while remaining and len(chosen) < limit:
            best = remaining[0]
            floor = self.of(best) - self.settings.variety_tolerance
            film = next(
                (
                    item
                    for item in remaining
                    if not directors & {person.tmdb_id for person in item.directors}
                    and self.is_known(item) == self.is_known(best)
                    and self.of(item) >= floor
                ),
                best,
            )
            chosen.append(film)
            remaining.remove(film)
            directors |= {person.tmdb_id for person in film.directors}
        return tuple(chosen)


def read_affection(library: Library, settings: AffectionSettings) -> Affection:
    return Affection(ratings=library.ratings, liked=library.liked, settings=settings)
