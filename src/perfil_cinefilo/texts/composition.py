from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class Part(StrEnum):
    TENSION = "tension"
    ASIDE = "aside"
    TRAITS = "traits"
    HABITS = "habits"
    TURN = "turn"


# Parágrafos na ordem de leitura, cada um com as partes que junta
Shape = tuple[tuple[Part, ...], ...]


@dataclass(frozen=True, slots=True)
class ReadingSettings:
    maximum_words: int
    target_words: tuple[int, ...]
    minimum_paragraphs: int
    verdict_traits: int
    minimum_person_films: int
    common_home_from: int
    shapes: tuple[Shape, ...]


@dataclass(frozen=True, slots=True)
class SceneSettings:
    devoted_director_ratio: float
    minimum_director_films: int
    long_span_years: int
    short_span_years: int
    few_countries: int
    many_countries: int
    country_choices: int
    country_minimum_ratio: float
    minimum_country_films: int


@dataclass(frozen=True, slots=True)
class HabitSettings:
    old_home_before: int
    recent_home_from: int
    clashes: Mapping[str, frozenset[str]]


@dataclass(frozen=True, slots=True)
class Composition:
    # Medidas de montagem do texto: o que cabe e em que ordem. O que é marcante já veio decidido no Portrait
    reading: ReadingSettings
    scenes: SceneSettings
    habits: HabitSettings


def composition_from_table(table: Mapping[str, Any]) -> Composition:
    reading, habits = table["reading"], table["habits"]
    return Composition(
        reading=ReadingSettings(
            maximum_words=reading["maximum_words"],
            target_words=tuple(reading["target_words"]),
            minimum_paragraphs=reading["minimum_paragraphs"],
            verdict_traits=reading["verdict_traits"],
            minimum_person_films=reading["minimum_person_films"],
            common_home_from=reading["common_home_from"],
            shapes=tuple(
                tuple(tuple(Part(part) for part in paragraph) for paragraph in shape)
                for shape in reading["shapes"]
            ),
        ),
        scenes=SceneSettings(**table["scenes"]),
        habits=HabitSettings(
            old_home_before=habits["old_home_before"],
            recent_home_from=habits["recent_home_from"],
            clashes={habit: frozenset(temperaments) for habit, temperaments in habits["clashes"].items()},
        ),
    )
