from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from perfil_cinefilo.domain.film import Film, Person, WikidataEntity

SlotValue = str | int | float | Film | Person | WikidataEntity | tuple[Film, ...]


class Theme(StrEnum):
    AUTHORS = "authors"
    B_SIDE = "b_side"
    RATINGS = "ratings"
    CANON = "canon"
    GEOGRAPHY = "geography"
    TIME = "time"
    MOVEMENTS = "movements"
    NICHE = "niche"
    HABITS = "habits"
    EVOLUTION = "evolution"
    PARADOXES = "paradoxes"


class Intensity(StrEnum):
    STRONG = "strong"
    MEDIUM = "medium"
    LIGHT = "light"


@dataclass(frozen=True, slots=True)
class Finding:
    # RN-51: o que o detector encontrou, antes de pontuar
    detector: str
    theme: Theme
    magnitude: float
    sample_size: int
    slots: Mapping[str, SlotValue] = field(default_factory=lambda: {})
    evidence: tuple[int, ...] = ()
    cites_concrete: bool = False


@dataclass(frozen=True, slots=True)
class ScoredFinding:
    finding: Finding
    surprise: float
    confidence: float
    score: float
    eligible: bool
    intensity: Intensity
    provisional: bool
