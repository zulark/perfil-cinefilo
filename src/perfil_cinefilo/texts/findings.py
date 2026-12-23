from dataclasses import dataclass

from perfil_cinefilo.domain.film import Film, Person, WikidataEntity
from perfil_cinefilo.domain.finding import ScoredFinding, SlotValue
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.texts.bank import TextBank
from perfil_cinefilo.texts.formatting import format_decimal, format_duration, format_stars
from perfil_cinefilo.texts.grammar import Inflected

SHORT_TEXT_LIMIT = 120
STAR_SLOTS = frozenset({"lowest", "average"})


@dataclass(frozen=True, slots=True)
class FindingText:
    text: str
    # RN-60: versão de card, com no máximo 120 caracteres
    short_text: str


def render_finding(item: ScoredFinding, bank: TextBank, fingerprint: str) -> FindingText:
    finding = item.finding
    slots = {name: finding_slot(name, value, bank) for name, value in finding.slots.items()}
    prefix = f"findings.{finding.detector}"
    return FindingText(
        text=bank.choose(f"{prefix}.{item.intensity.value}", fingerprint, slots).text,
        short_text=bank.choose(f"{prefix}.short", fingerprint, slots, limit=SHORT_TEXT_LIMIT).text,
    )


def finding_slot(name: str, value: SlotValue, bank: TextBank) -> Inflected:
    locale = bank.locale
    match name, value:
        case _, Film():
            return bank.grammar.film(value)
        case _, Person():
            return bank.grammar.person(value)
        case _, WikidataEntity():
            return bank.grammar.movement(value)
        case "trait", str():
            return bank.grammar.trait(bank.text(f"traits.{value}.phrase"))
        case "country", str():
            return bank.grammar.country(value, bank.country_name(value))
        case "decade", int():
            return bank.grammar.decade(value)
        case "year", int() | float():
            return Inflected(str(round(value)))
        case "runtime", int() | float():
            return Inflected(format_duration(round(value), locale))
        case "share", int() | float():
            return Inflected(f"{format_decimal(value * 100, locale, places=0)}%")
        case _, int() | float() if name in STAR_SLOTS:
            return Inflected(_stars(value, locale))
        case _, int():
            return bank.grammar.count(value)
        case _:
            raise TypeError(f"{name}: {type(value).__name__} não tem forma de texto")


def _stars(value: float, locale: Locale) -> str:
    # Nota exata em meias estrelas vira símbolo; média vira número com estrela
    if (value * 2).is_integer():
        return format_stars(value)
    return f"{format_decimal(value, locale)}★"
