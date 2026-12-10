from dataclasses import dataclass

from perfil_cinefilo.domain.film import DatedMovement, Film, WikidataEntity


@dataclass(frozen=True, slots=True)
class MovementRule:
    years_before_start: int
    years_after_end: int
    open_period_years: int


def movements_of(film: Film, rule: MovementRule) -> tuple[WikidataEntity, ...]:
    # Movimentos do próprio filme, mais os do diretor quando o filme cai no período e no país do movimento
    found = {entity.qid: entity for entity in film.movements}
    for movement in film.director_movements:
        if movement.entity.qid not in found and _applies_to(film, movement, rule):
            found[movement.entity.qid] = movement.entity
    return tuple(found[qid] for qid in sorted(found))


def inferred_movements(film: Film, rule: MovementRule) -> tuple[WikidataEntity, ...]:
    direct = {entity.qid for entity in film.movements}
    return tuple(entity for entity in movements_of(film, rule) if entity.qid not in direct)


def _applies_to(film: Film, movement: DatedMovement, rule: MovementRule) -> bool:
    # O país só filtra quando o Wikidata informa o do movimento e o TMDB informa o do filme
    if movement.countries and film.countries and not set(movement.countries) & set(film.countries):
        return False
    return _within_period(film.release_year, movement, rule)


def _within_period(year: int | None, movement: DatedMovement, rule: MovementRule) -> bool:
    if year is None or movement.start_year is None:
        return False
    end = movement.end_year if movement.end_year is not None else movement.start_year + rule.open_period_years
    return movement.start_year - rule.years_before_start <= year <= end + rule.years_after_end
