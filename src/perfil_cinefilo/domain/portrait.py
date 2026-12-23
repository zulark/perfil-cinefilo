from dataclasses import dataclass
from enum import StrEnum

from perfil_cinefilo.domain.film import Film, Person


class Temperament(StrEnum):
    # A ordem é a do radar: vizinhos conversam entre si
    ENCHANTMENT = "enchantment"
    ROMANCE = "romance"
    YOUTH = "youth"
    IRONY = "irony"
    ADRENALINE = "adrenaline"
    OTHER_WORLDS = "other_worlds"
    REALITY = "reality"
    CRIME = "crime"
    FEAR = "fear"
    MELANCHOLY = "melancholy"
    DISQUIET = "disquiet"


@dataclass(frozen=True, slots=True)
class TemperamentReading:
    temperament: Temperament
    film_count: int
    share: float
    # Altura no radar, de 0 a 1: o mais forte da pessoa vale 1
    level: float


@dataclass(frozen=True, slots=True)
class TraitReading:
    # Traço = gosto específico (slasher, conto de fadas, noir), com os filmes que o sustentam
    trait: str
    temperament: Temperament
    film_count: int
    share: float
    strength: float
    films: tuple[Film, ...]


@dataclass(frozen=True, slots=True)
class ConflictSide:
    temperament: Temperament
    traits: tuple[TraitReading, ...]
    film: Film


@dataclass(frozen=True, slots=True)
class Conflict:
    # Os dois temperamentos que mandam na estante; o primeiro é o mais forte
    first: ConflictSide
    second: ConflictSide


@dataclass(frozen=True, slots=True)
class PersonPresence:
    person: Person
    film_count: int
    films: tuple[Film, ...]


@dataclass(frozen=True, slots=True)
class DecadePresence:
    decade: int
    film_count: int


@dataclass(frozen=True, slots=True)
class Timeline:
    decades: tuple[DecadePresence, ...]
    span_years: int
    home_decade: int
    oldest: Film
    highlights: tuple[Film, ...]


@dataclass(frozen=True, slots=True)
class CountryPresence:
    code: str
    film_count: int


@dataclass(frozen=True, slots=True)
class Places:
    country_count: int
    countries: tuple[CountryPresence, ...]


@dataclass(frozen=True, slots=True)
class Credits:
    # A ficha técnica do filme da pessoa: quem mais aparece em cada função
    director: PersonPresence | None
    writer: PersonPresence | None
    cinematographer: PersonPresence | None
    composer: PersonPresence | None
    cast: tuple[PersonPresence, ...]


@dataclass(frozen=True, slots=True)
class Habit:
    # Eixo com polo forte o bastante para virar assunto na leitura
    axis: str
    pole: str
    strength: float


@dataclass(frozen=True, slots=True)
class Portrait:
    username: str | None
    film_count: int
    total_minutes: int
    temperaments: tuple[TemperamentReading, ...]
    traits: tuple[TraitReading, ...]
    conflict: Conflict | None
    # Temperamento quase ausente, só quando a ausência é clara
    absent: Temperament | None
    directors: tuple[PersonPresence, ...]
    timeline: Timeline | None
    places: Places
    credits: Credits
    habits: tuple[Habit, ...]
    # RN-61: impressão da entrada, escolhe as variantes de texto
    fingerprint: str
