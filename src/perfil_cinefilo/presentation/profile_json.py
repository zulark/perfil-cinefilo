import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from perfil_cinefilo.analysis.engine import Profile
from perfil_cinefilo.domain.film import Film
from perfil_cinefilo.domain.finding import ScoredFinding
from perfil_cinefilo.domain.portrait import Conflict, ConflictSide, PersonPresence, Portrait, Timeline
from perfil_cinefilo.texts.bank import TextBank
from perfil_cinefilo.texts.findings import FindingText
from perfil_cinefilo.texts.portrait_text import ConflictText, PortraitText

ProfileJson = dict[str, Any]

# Uma observação pode se apoiar em dezenas de filmes; o card mostra só os primeiros
EVIDENCE_FILMS_SHOWN = 6


@dataclass(frozen=True, slots=True)
class Versions:
    # RN-92; sem população calibrada, a versão dela é None
    engine: str
    population: str | None
    texts: str


@dataclass(frozen=True, slots=True)
class Coverage:
    films: int
    matched: int
    unmatched: int
    rated: int


def profile_to_json(
    profile: Profile,
    text: PortraitText,
    findings: Sequence[FindingText],
    bank: TextBank,
    photos: Mapping[int, str | None],
    coverage: Coverage,
    versions: Versions,
    warnings: Sequence[str] = (),
) -> ProfileJson:
    # Contrato em tests/fixtures/profile_example.json: o front recebe tudo pronto e não recalcula nada
    return _ProfileWriter(profile, bank, photos).write(text, findings, coverage, versions, warnings)


def serialize_profile(profile: ProfileJson) -> str:
    # RN-90: mesma entrada, mesmos bytes
    return json.dumps(profile, ensure_ascii=False, indent=2, sort_keys=True)


class _ProfileWriter:
    def __init__(self, profile: Profile, bank: TextBank, photos: Mapping[int, str | None]) -> None:
        self._profile = profile
        self._portrait: Portrait = profile.portrait
        self._bank = bank
        self._photos = photos

    def write(
        self,
        text: PortraitText,
        findings: Sequence[FindingText],
        coverage: Coverage,
        versions: Versions,
        warnings: Sequence[str],
    ) -> ProfileJson:
        portrait = self._portrait
        return {
            "versions": {
                "engine": versions.engine,
                "population": versions.population,
                "texts": versions.texts,
            },
            "locale": self._bank.locale.value,
            "username": portrait.username,
            "coverage": {
                "films": coverage.films,
                "matched": coverage.matched,
                "unmatched": coverage.unmatched,
                "rated": coverage.rated,
            },
            "short": self._profile.short,
            "totals": {"films": portrait.film_count, "hours": portrait.total_minutes // 60},
            "persona": {"title": text.persona, "tagline": text.tagline},
            "reading": {"paragraphs": list(text.reading), "verdict": text.verdict},
            "temperaments": {
                "items": [
                    {
                        "id": reading.temperament.value,
                        "name": self._bank.temperament_name(reading.temperament),
                        "level": round(reading.level, 2),
                        "share": round(reading.share, 4),
                        "film_count": reading.film_count,
                    }
                    for reading in portrait.temperaments
                ],
                "text": text.temperaments,
            },
            "traits": [
                {
                    "id": trait.trait,
                    "name": self._bank.trait_name(trait.trait),
                    "temperament": trait.temperament.value,
                    "film_count": trait.film_count,
                    "films": self._films(trait.films),
                }
                for trait in portrait.traits
            ],
            "conflict": self._conflict(portrait.conflict, text.conflict),
            "directors": {
                "people": [self._person(presence) for presence in portrait.directors],
                "text": text.directors or "",
            },
            "timeline": self._timeline(portrait.timeline, text.timeline),
            "places": {
                "country_count": portrait.places.country_count,
                "countries": [
                    {
                        "code": country.code,
                        "name": self._bank.country_name(country.code),
                        "film_count": country.film_count,
                    }
                    for country in portrait.places.countries
                ],
                "text": text.places or "",
            },
            "credits": self._credits(),
            "findings": [
                self._finding(item, finding_text)
                for item, finding_text in zip(self._profile.selected, findings, strict=True)
            ],
            "warnings": list(warnings),
        }

    def _film(self, film: Film) -> ProfileJson:
        return {
            "tmdb_id": film.tmdb_id,
            # RN-65
            "title": film.title(self._bank.locale),
            "year": film.release_year,
            "poster_path": film.poster_path,
            "rating": self._profile.library.ratings.get(film.tmdb_id),
        }

    def _films(self, films: Iterable[Film]) -> list[ProfileJson]:
        return [self._film(film) for film in films]

    def _person(self, presence: PersonPresence) -> ProfileJson:
        return {
            "tmdb_id": presence.person.tmdb_id,
            "name": presence.person.name,
            "film_count": presence.film_count,
            "photo_path": self._photos.get(presence.person.tmdb_id),
            "films": self._films(presence.films),
        }

    def _credits(self) -> ProfileJson:
        credits = self._portrait.credits
        main_crew = {
            "director": credits.director,
            "writer": credits.writer,
            "cinematographer": credits.cinematographer,
            "composer": credits.composer,
        }
        return {
            **{role: self._person(presence) if presence else None for role, presence in main_crew.items()},
            "cast": [self._person(presence) for presence in credits.cast],
        }

    def _conflict(self, conflict: Conflict | None, text: ConflictText | None) -> ProfileJson | None:
        if conflict is None or text is None:
            return None
        return {
            "first": self._conflict_side(conflict.first, text.first_label),
            "second": self._conflict_side(conflict.second, text.second_label),
            "text": text.text,
        }

    def _conflict_side(self, side: ConflictSide, label: str) -> ProfileJson:
        return {
            "temperament": side.temperament.value,
            "name": self._bank.temperament_name(side.temperament),
            "label": label,
            "film": self._film(side.film),
        }

    def _timeline(self, timeline: Timeline | None, text: str | None) -> ProfileJson | None:
        if timeline is None:
            return None
        return {
            "decades": [
                {"decade": presence.decade, "film_count": presence.film_count}
                for presence in timeline.decades
            ],
            "span_years": timeline.span_years,
            "home_decade": timeline.home_decade,
            "oldest": self._film(timeline.oldest),
            "highlights": self._films(timeline.highlights),
            "text": text or "",
        }

    def _finding(self, item: ScoredFinding, text: FindingText) -> ProfileJson:
        films = self._profile.library.films
        evidence = [films[movie_id] for movie_id in item.finding.evidence if movie_id in films]
        return {
            "detector": item.finding.detector,
            "theme": item.finding.theme.value,
            "intensity": item.intensity.value,
            "text": text.text,
            "short_text": text.short_text,
            "evidence": self._films(evidence[:EVIDENCE_FILMS_SHOWN]),
        }
