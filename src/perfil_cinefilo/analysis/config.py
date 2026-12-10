from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from perfil_cinefilo.analysis.movements import MovementRule
from perfil_cinefilo.domain.library import Mode


@dataclass(frozen=True, slots=True)
class AxisDefinition:
    axis: str
    metric: str
    minimum: Mapping[Mode, int]


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    minimum_distinct_films: Mapping[Mode, int]
    world_rating_minimum_votes: int
    tender_genres: frozenset[int]
    tender_minimum_rating: float
    adrenaline_genres: frozenset[int]
    loyalty_director_minimum_films: int
    axes: tuple[AxisDefinition, ...]
    movement_rule: MovementRule


def parse_analysis_config(data: Mapping[str, Any]) -> AnalysisConfig:
    # Recebe o TOML já lido: a leitura do arquivo fica fora do núcleo
    return AnalysisConfig(
        minimum_distinct_films=_by_mode(data["library"]["minimum_distinct_films"]),
        world_rating_minimum_votes=int(data["world_rating"]["minimum_votes"]),
        tender_genres=frozenset(int(genre) for genre in data["tenderness"]["genres"]),
        tender_minimum_rating=float(data["tenderness"]["minimum_rating"]),
        adrenaline_genres=frozenset(int(genre) for genre in data["adrenaline"]["genres"]),
        loyalty_director_minimum_films=int(data["loyalty"]["director_minimum_films"]),
        axes=tuple(
            AxisDefinition(
                axis=axis, metric=str(definition["metric"]), minimum=_by_mode(definition["minimum"])
            )
            for axis, definition in data["axes"].items()
        ),
        movement_rule=MovementRule(
            years_before_start=int(data["movements"]["years_before_start"]),
            years_after_end=int(data["movements"]["years_after_end"]),
            open_period_years=int(data["movements"]["open_period_years"]),
        ),
    )


def _by_mode(values: Mapping[str, Any]) -> dict[Mode, int]:
    return {mode: int(values[mode.value]) for mode in Mode}
