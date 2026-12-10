from perfil_cinefilo.domain.film import Film, Person, WikidataEntity
from perfil_cinefilo.domain.finding import Finding, SlotValue
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.texts.formatting import format_decimal, format_duration, format_integer, format_stars
from perfil_cinefilo.texts.messages import Messages

STAR_SLOTS = frozenset({"rating", "lowest", "average"})
SHARE_SLOTS = frozenset({"share"})
DURATION_SLOTS = frozenset({"runtime"})
YEAR_SLOTS = frozenset({"year"})


def render_finding(finding: Finding, messages: Messages) -> str:
    # Uma linha por detector por enquanto; as variantes por intensidade vêm no lote de textos (RN-56)
    slots = {name: format_slot(name, value, messages.locale) for name, value in finding.slots.items()}
    return messages.render(f"findings.{finding.detector}", **slots)


def format_slot(name: str, value: SlotValue, locale: Locale) -> str:
    match value:
        case Film():
            return value.title(locale)
        case Person():
            return value.name
        case WikidataEntity():
            return value.label(locale)
        case tuple():
            return ", ".join(film.title(locale) for film in value)
        case str():
            return value
        case _ if name in SHARE_SLOTS:
            return f"{format_decimal(value * 100, locale, places=0)}%"
        case _ if name in STAR_SLOTS:
            return _stars(value, locale)
        case _ if name in DURATION_SLOTS:
            return format_duration(round(value), locale)
        case _ if name in YEAR_SLOTS:
            return str(round(value))
        case int():
            return format_integer(value, locale)
        case _:
            return format_decimal(value, locale)


def _stars(value: float, locale: Locale) -> str:
    # Nota exata em meias estrelas vira símbolo; média vira número com estrela
    if (value * 2).is_integer():
        return format_stars(value)
    return f"{format_decimal(value, locale)}★"
