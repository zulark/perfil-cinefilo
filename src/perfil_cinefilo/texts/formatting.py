from datetime import date

from perfil_cinefilo.domain.locale import Locale


def format_integer(value: int, locale: Locale) -> str:
    # RN-64 e RN-68: 1.843 no português, 1,843 no inglês
    grouped = f"{value:,}"
    return grouped.replace(",", ".") if locale is Locale.PORTUGUESE else grouped


def format_decimal(value: float, locale: Locale, places: int = 1) -> str:
    formatted = f"{value:,.{places}f}"
    if locale is Locale.PORTUGUESE:
        return formatted.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return formatted


def format_date(value: date, locale: Locale) -> str:
    return value.strftime("%d/%m/%Y") if locale is Locale.PORTUGUESE else value.isoformat()


def format_stars(rating: float) -> str:
    full_stars = int(rating)
    return "★" * full_stars + ("½" if rating - full_stars else "")


def format_duration(minutes: int, locale: Locale) -> str:
    # RN-64 e RN-68: 2h21 no português, 2h21m no inglês
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours}h{rest:02d}" if locale is Locale.PORTUGUESE else f"{hours}h{rest:02d}m"
