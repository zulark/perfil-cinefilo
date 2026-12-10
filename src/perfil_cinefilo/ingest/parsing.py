from datetime import date

from perfil_cinefilo.domain.library import is_valid_rating


def parse_year(value: str) -> int | None:
    return int(value) if value.isdigit() else None


def parse_rating(value: str) -> float | None:
    try:
        rating = float(value)
    except ValueError:
        return None
    return rating if is_valid_rating(rating) else None


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
