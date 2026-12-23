from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from perfil_cinefilo.analysis.movements import MovementRule
from perfil_cinefilo.analysis.traits import TraitCatalog, parse_trait_catalog
from perfil_cinefilo.domain.portrait import Temperament

DEFAULT_CONFIDENCE_K = 10.0


@dataclass(frozen=True, slots=True)
class AxisDefinition:
    axis: str
    metric: str
    minimum: int


@dataclass(frozen=True, slots=True)
class TitleSettings:
    minimum_strength: float
    excluded_pairs: frozenset[frozenset[str]]
    excluded_axes: frozenset[str]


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
class PresenceSettings:
    # Quanto a presença de um gosto se destaca do comum: encolhimento da amostra e contraste da escala
    shrinkage: float
    contrast: float


@dataclass(frozen=True, slots=True)
class TemperamentSettings:
    genres: Mapping[int, Temperament]
    last_resort_genres: Mapping[int, Temperament]
    genre_weight: float
    presence: PresenceSettings


@dataclass(frozen=True, slots=True)
class TraitSettings:
    presence: PresenceSettings
    minimum_films: int
    maximum_traits: int
    maximum_per_temperament: int
    films_each: int
    presence_weight: float


@dataclass(frozen=True, slots=True)
class AffectionSettings:
    # Sem nota, a curtida ou a falta dela viram uma nota estimada
    liked_bonus: float
    liked_without_rating: float
    seen_without_rating: float
    known_from_votes: int
    # Diferença de afeto aceita para trocar um filme por outro de diretor diferente
    variety_tolerance: float


@dataclass(frozen=True, slots=True)
class PeopleSettings:
    directors: int
    cast: int
    films_each: int
    minimum_films: int
    cast_excluded_genres: frozenset[int]
    alternative_ratio: float


@dataclass(frozen=True, slots=True)
class ConflictSettings:
    minimum_films: int
    minimum_level: float
    own_weight: float
    other_weight: float
    minimum_affection: float
    traits_each: int


@dataclass(frozen=True, slots=True)
class AbsenceSettings:
    minimum_films: int
    maximum_ratio: float


@dataclass(frozen=True, slots=True)
class PortraitSettings:
    conflict: ConflictSettings
    absence: AbsenceSettings
    highlights: int
    countries: int
    maximum_habits: int
    habit_minimum_strength: float
    habit_excluded_axes: frozenset[str]


@dataclass(frozen=True, slots=True)
class SignalSettings:
    # Países e compositores que chegam a todo mundo, e como reconhecer animação e continuação
    default_countries: frozenset[str]
    default_composers: frozenset[int]
    animation_genre: int
    sequel_keywords: frozenset[str]


@dataclass(frozen=True, slots=True)
class DetectorSettings:
    k: float
    provisional_surprise: float
    values: Mapping[str, float]

    def value(self, name: str) -> float:
        return self.values[name]


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    minimum_distinct_films: int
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
    traits: TraitCatalog
    temperaments: TemperamentSettings
    trait_presence: TraitSettings
    affection: AffectionSettings
    people: PeopleSettings
    portrait: PortraitSettings
    signals: SignalSettings


def parse_analysis_config(data: Mapping[str, Any], traits: Mapping[str, Mapping[str, Any]]) -> AnalysisConfig:
    # Recebe os dois TOML já lidos: a leitura dos arquivos fica fora do núcleo
    title, scoring, canon = data["title"], data["scoring"], data["canon"]
    return AnalysisConfig(
        minimum_distinct_films=int(data["library"]["minimum_distinct_films"]),
        world_rating_minimum_votes=int(data["world_rating"]["minimum_votes"]),
        tender_genres=frozenset(int(genre) for genre in data["tenderness"]["genres"]),
        tender_minimum_rating=float(data["tenderness"]["minimum_rating"]),
        adrenaline_genres=frozenset(int(genre) for genre in data["adrenaline"]["genres"]),
        loyalty_director_minimum_films=int(data["loyalty"]["director_minimum_films"]),
        axes=tuple(
            AxisDefinition(axis=axis, metric=str(definition["metric"]), minimum=int(definition["minimum"]))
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
            excluded_axes=frozenset(str(axis) for axis in title["excluded_axes"]),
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
        traits=parse_trait_catalog(traits),
        temperaments=_temperament_settings(data["temperaments"]),
        trait_presence=_trait_settings(data["traits"]),
        affection=_affection_settings(data["affection"]),
        people=_people_settings(data["people"]),
        portrait=_portrait_settings(data["portrait"]),
        signals=SignalSettings(
            default_countries=frozenset(str(country) for country in data["signals"]["default_countries"]),
            default_composers=frozenset(int(person) for person in data["signals"]["default_composers"]),
            animation_genre=int(data["signals"]["animation_genre"]),
            sequel_keywords=frozenset(str(keyword) for keyword in data["signals"]["sequel_keywords"]),
        ),
    )


def _presence_settings(settings: Mapping[str, Any]) -> PresenceSettings:
    return PresenceSettings(shrinkage=float(settings["shrinkage"]), contrast=float(settings["contrast"]))


def _temperament_settings(settings: Mapping[str, Any]) -> TemperamentSettings:
    def by_genre(name: str) -> dict[int, Temperament]:
        return {int(genre): Temperament(temperament) for genre, temperament in settings[name].items()}

    return TemperamentSettings(
        genres=by_genre("genres"),
        last_resort_genres=by_genre("last_resort_genres"),
        genre_weight=float(settings["genre_weight"]),
        presence=_presence_settings(settings),
    )


def _trait_settings(settings: Mapping[str, Any]) -> TraitSettings:
    return TraitSettings(
        presence=_presence_settings(settings),
        minimum_films=int(settings["minimum_films"]),
        maximum_traits=int(settings["maximum_traits"]),
        maximum_per_temperament=int(settings["maximum_per_temperament"]),
        films_each=int(settings["films_each"]),
        presence_weight=float(settings["presence_weight"]),
    )


def _affection_settings(settings: Mapping[str, Any]) -> AffectionSettings:
    return AffectionSettings(
        liked_bonus=float(settings["liked_bonus"]),
        liked_without_rating=float(settings["liked_without_rating"]),
        seen_without_rating=float(settings["seen_without_rating"]),
        known_from_votes=int(settings["known_from_votes"]),
        variety_tolerance=float(settings["variety_tolerance"]),
    )


def _people_settings(settings: Mapping[str, Any]) -> PeopleSettings:
    return PeopleSettings(
        directors=int(settings["directors"]),
        cast=int(settings["cast"]),
        films_each=int(settings["films_each"]),
        minimum_films=int(settings["minimum_films"]),
        cast_excluded_genres=frozenset(int(genre) for genre in settings["cast_excluded_genres"]),
        alternative_ratio=float(settings["alternative_ratio"]),
    )


def _portrait_settings(settings: Mapping[str, Any]) -> PortraitSettings:
    conflict, absence, habits = settings["conflict"], settings["absence"], settings["habits"]
    return PortraitSettings(
        conflict=ConflictSettings(
            minimum_films=int(conflict["minimum_films"]),
            minimum_level=float(conflict["minimum_level"]),
            own_weight=float(conflict["own_weight"]),
            other_weight=float(conflict["other_weight"]),
            minimum_affection=float(conflict["minimum_affection"]),
            traits_each=int(conflict["traits_each"]),
        ),
        absence=AbsenceSettings(
            minimum_films=int(absence["minimum_films"]),
            maximum_ratio=float(absence["maximum_ratio"]),
        ),
        highlights=int(settings["highlights"]),
        countries=int(settings["countries"]),
        maximum_habits=int(habits["maximum"]),
        habit_minimum_strength=float(habits["minimum_strength"]),
        habit_excluded_axes=frozenset(str(axis) for axis in habits["excluded_axes"]),
    )


def _detector_settings(settings: Mapping[str, Any]) -> DetectorSettings:
    values = {
        name: float(value) for name, value in settings.items() if name not in {"k", "provisional_surprise"}
    }
    return DetectorSettings(
        k=float(settings.get("k", DEFAULT_CONFIDENCE_K)),
        provisional_surprise=float(settings["provisional_surprise"]),
        values=values,
    )
