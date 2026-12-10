from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from perfil_cinefilo.analysis.movements import MovementRule
from perfil_cinefilo.domain.library import Mode

DEFAULT_CONFIDENCE_K = 10.0


@dataclass(frozen=True, slots=True)
class AxisDefinition:
    axis: str
    metric: str
    minimum: Mapping[Mode, int]


@dataclass(frozen=True, slots=True)
class TitleSettings:
    minimum_strength: float
    excluded_pairs: frozenset[frozenset[str]]
    excluded_axes: Mapping[Mode, frozenset[str]]


@dataclass(frozen=True, slots=True)
class ScoringSettings:
    specificity_bonus: float
    eligible_surprise: float
    eligible_confidence: float
    strong_surprise: float
    medium_surprise: float
    maximum_findings: int
    maximum_per_theme: int
    short_profile_below: int


@dataclass(frozen=True, slots=True)
class CanonSettings:
    awards: frozenset[str]
    world_rating: float
    maximum_votes: int


@dataclass(frozen=True, slots=True)
class DetectorSettings:
    # Limiares de um detector; um valor pode ser único ou variar por modo
    k: float
    provisional_surprise: float
    values: Mapping[str, float | Mapping[Mode, float]]

    def value(self, name: str, mode: Mode) -> float:
        setting = self.values[name]
        return setting[mode] if isinstance(setting, Mapping) else setting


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
    obscurity_exclude_recent_years: int
    title: TitleSettings
    scoring: ScoringSettings
    canon: CanonSettings
    detectors: Mapping[str, DetectorSettings]


def parse_analysis_config(data: Mapping[str, Any]) -> AnalysisConfig:
    # Recebe o TOML já lido: a leitura do arquivo fica fora do núcleo
    title, scoring, canon = data["title"], data["scoring"], data["canon"]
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
        obscurity_exclude_recent_years=int(data["obscurity"]["exclude_recent_years"]),
        title=TitleSettings(
            minimum_strength=float(title["minimum_strength"]),
            excluded_pairs=frozenset(
                frozenset(str(axis) for axis in pair) for pair in title["excluded_pairs"]
            ),
            excluded_axes={
                Mode.QUICK: frozenset(str(axis) for axis in title["quick_excluded_axes"]),
                Mode.COMPLETE: frozenset(),
            },
        ),
        scoring=ScoringSettings(
            specificity_bonus=float(scoring["specificity_bonus"]),
            eligible_surprise=float(scoring["eligible_surprise"]),
            eligible_confidence=float(scoring["eligible_confidence"]),
            strong_surprise=float(scoring["strong_surprise"]),
            medium_surprise=float(scoring["medium_surprise"]),
            maximum_findings=int(scoring["maximum_findings"]),
            maximum_per_theme=int(scoring["maximum_per_theme"]),
            short_profile_below=int(scoring["short_profile_below"]),
        ),
        canon=CanonSettings(
            awards=frozenset(str(award) for award in canon["awards"]),
            world_rating=float(canon["world_rating"]),
            maximum_votes=int(canon["maximum_votes"]),
        ),
        detectors={
            detector: _detector_settings(settings) for detector, settings in data.get("detectors", {}).items()
        },
    )


def _detector_settings(settings: Mapping[str, Any]) -> DetectorSettings:
    values: dict[str, float | Mapping[Mode, float]] = {}
    for name, value in settings.items():
        if name in {"k", "provisional_surprise"}:
            continue
        if isinstance(value, dict):
            per_mode = cast(dict[str, Any], value)
            values[name] = {mode: float(per_mode[mode.value]) for mode in Mode}
        else:
            values[name] = float(value)
    return DetectorSettings(
        k=float(settings.get("k", DEFAULT_CONFIDENCE_K)),
        provisional_surprise=float(settings["provisional_surprise"]),
        values=values,
    )


def _by_mode(values: Mapping[str, Any]) -> dict[Mode, int]:
    return {mode: int(values[mode.value]) for mode in Mode}
