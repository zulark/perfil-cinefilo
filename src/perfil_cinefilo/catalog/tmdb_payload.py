from collections.abc import Iterable, Mapping
from typing import Any

from perfil_cinefilo.domain.film import CreditRole, Film, Gender, NamedEntity, Person

CAST_SIZE = 5
TMDB_GENDERS = {1: Gender.FEMALE, 2: Gender.MALE, 3: Gender.NON_BINARY}
CREW_JOBS = {
    "Director": CreditRole.DIRECTOR,
    "Director of Photography": CreditRole.CINEMATOGRAPHER,
    "Original Music Composer": CreditRole.COMPOSER,
    "Music": CreditRole.COMPOSER,
    "Screenplay": CreditRole.WRITER,
    "Writer": CreditRole.WRITER,
}

Payload = Mapping[str, Any]


def film_from_payload(payload: Payload) -> Film | None:
    # RN-16: filme adulto não entra no catálogo
    if payload.get("adult"):
        return None
    credits: Payload = payload.get("credits") or {}
    crew = _crew_by_role(credits.get("crew") or [])
    cast = sorted(credits.get("cast") or [], key=lambda member: member.get("order", 0))
    return Film(
        tmdb_id=int(payload["id"]),
        original_title=payload.get("original_title") or payload.get("title") or "",
        title_portuguese=_portuguese_title(payload),
        title_english=payload.get("title") or None,
        original_language=payload.get("original_language") or None,
        release_year=_release_year(payload.get("release_date")),
        runtime=payload.get("runtime") or None,
        countries=_countries(payload),
        # O TMDB às vezes repete um gênero; a ordem da primeira aparição é a que vale (RN-22)
        genres=tuple(dict.fromkeys(int(genre["id"]) for genre in payload.get("genres") or [])),
        keywords=_named_entities((payload.get("keywords") or {}).get("keywords") or []),
        companies=_named_entities(payload.get("production_companies") or []),
        directors=crew[CreditRole.DIRECTOR],
        cinematographers=crew[CreditRole.CINEMATOGRAPHER],
        composers=crew[CreditRole.COMPOSER],
        writers=crew[CreditRole.WRITER],
        cast=_unique_people(cast)[:CAST_SIZE],
        vote_count=int(payload.get("vote_count") or 0),
        vote_average=_optional_float(payload.get("vote_average")),
        popularity=_optional_float(payload.get("popularity")),
        poster_path=payload.get("poster_path") or None,
    )


def _crew_by_role(crew: Iterable[Payload]) -> dict[CreditRole, tuple[Person, ...]]:
    people: dict[CreditRole, dict[int, Person]] = {role: {} for role in CreditRole}
    for member in crew:
        role = CREW_JOBS.get(member.get("job", ""))
        if role is not None:
            person = _person(member)
            people[role].setdefault(person.tmdb_id, person)
    return {role: tuple(members.values()) for role, members in people.items()}


def _unique_people(members: Iterable[Payload]) -> tuple[Person, ...]:
    # A mesma pessoa pode aparecer mais de uma vez no elenco, uma por personagem
    people: dict[int, Person] = {}
    for member in members:
        person = _person(member)
        people.setdefault(person.tmdb_id, person)
    return tuple(people.values())


def _person(member: Payload) -> Person:
    return Person(
        tmdb_id=int(member["id"]),
        name=member.get("name") or "",
        gender=TMDB_GENDERS.get(member.get("gender") or 0, Gender.UNKNOWN),
    )


def _named_entities(items: Iterable[Payload]) -> tuple[NamedEntity, ...]:
    seen: dict[int, NamedEntity] = {}
    for item in items:
        seen.setdefault(int(item["id"]), NamedEntity(tmdb_id=int(item["id"]), name=item.get("name") or ""))
    return tuple(seen.values())


def _portuguese_title(payload: Payload) -> str | None:
    translations = (payload.get("translations") or {}).get("translations") or []
    titles: dict[str, str] = {}
    for translation in translations:
        if translation.get("iso_639_1") == "pt":
            title = (translation.get("data") or {}).get("title") or ""
            if title:
                titles[translation.get("iso_3166_1") or ""] = title
    return titles.get("BR") or titles.get("PT") or next(iter(titles.values()), None)


def _countries(payload: Payload) -> tuple[str, ...]:
    # RN-23: origin_country; se vazio, production_countries
    origin = [code for code in payload.get("origin_country") or [] if code]
    if origin:
        return tuple(dict.fromkeys(origin))
    production = [country.get("iso_3166_1") for country in payload.get("production_countries") or []]
    return tuple(dict.fromkeys(code for code in production if code))


def _release_year(release_date: str | None) -> int | None:
    if release_date and release_date[:4].isdigit():
        return int(release_date[:4])
    return None


def _optional_float(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) else None
