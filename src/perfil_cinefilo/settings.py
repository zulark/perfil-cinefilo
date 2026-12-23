import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from perfil_cinefilo.analysis.config import AnalysisConfig, parse_analysis_config
from perfil_cinefilo.ingest.letterboxd_export import ExportLimits

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "settings.toml"
ANALYSIS_CONFIG_PATH = PROJECT_ROOT / "config" / "analysis.toml"
TRAITS_CONFIG_PATH = PROJECT_ROOT / "config" / "traits.toml"
ENVIRONMENT_FILE = PROJECT_ROOT / ".env"
WEB_DIRECTORY = PROJECT_ROOT / "web"
CONFIG_PATH_VARIABLE = "PERFIL_CINEFILO_CONFIG"
TMDB_TOKEN_VARIABLE = "TMDB_READ_TOKEN"
DATA_DIRECTORY_VARIABLE = "PERFIL_CINEFILO_DATA"
MEGABYTE = 1024 * 1024


@dataclass(frozen=True, slots=True)
class TmdbSettings:
    read_token: str | None
    requests_per_second: float
    concurrency: int
    max_attempts: int
    timeout_seconds: float
    retry_not_found_days: int
    photos_timeout_seconds: float


@dataclass(frozen=True, slots=True)
class WikidataSettings:
    batch_size: int
    timeout_seconds: float


@dataclass(frozen=True, slots=True)
class ApiSettings:
    host: str
    port: int
    max_simultaneous_analyses: int
    max_finished_analyses: int
    finished_analysis_minutes: float


@dataclass(frozen=True, slots=True)
class Settings:
    export_limits: ExportLimits
    letterboxd_timeout_seconds: float
    collector_delay_seconds: float
    collector_min_watched_films: int
    collector_max_follower_pages: int
    collector_max_film_pages: int
    tmdb: TmdbSettings
    wikidata: WikidataSettings
    api: ApiSettings
    unmatched_warning_share: float
    catalog_path: Path
    samples_directory: Path
    population_directory: Path
    web_directory: Path
    analysis: AnalysisConfig


def load_settings(path: Path | None = None) -> Settings:
    config_path = path or Path(os.environ.get(CONFIG_PATH_VARIABLE, DEFAULT_CONFIG_PATH))
    with config_path.open("rb") as config_file:
        config = tomllib.load(config_file)
    ingest, tmdb, wikidata, api = config["ingest"], config["tmdb"], config["wikidata"], config["api"]
    data_directory = Path(os.environ.get(DATA_DIRECTORY_VARIABLE, PROJECT_ROOT / "data"))
    return Settings(
        export_limits=ExportLimits(
            max_compressed_bytes=int(ingest["max_compressed_megabytes"] * MEGABYTE),
            max_uncompressed_bytes=int(ingest["max_uncompressed_megabytes"] * MEGABYTE),
            max_entries=int(ingest["max_entries"]),
        ),
        letterboxd_timeout_seconds=float(ingest["letterboxd_timeout_seconds"]),
        collector_delay_seconds=float(config["collector"]["delay_seconds"]),
        collector_min_watched_films=int(config["collector"]["min_watched_films"]),
        collector_max_follower_pages=int(config["collector"]["max_follower_pages"]),
        collector_max_film_pages=int(config["collector"]["max_film_pages"]),
        tmdb=TmdbSettings(
            read_token=_environment_value(TMDB_TOKEN_VARIABLE),
            requests_per_second=float(tmdb["requests_per_second"]),
            concurrency=int(tmdb["concurrency"]),
            max_attempts=int(tmdb["max_attempts"]),
            timeout_seconds=float(tmdb["timeout_seconds"]),
            retry_not_found_days=int(tmdb["retry_not_found_days"]),
            photos_timeout_seconds=float(tmdb["photos_timeout_seconds"]),
        ),
        wikidata=WikidataSettings(
            batch_size=int(wikidata["batch_size"]),
            timeout_seconds=float(wikidata["timeout_seconds"]),
        ),
        api=ApiSettings(
            host=str(api["host"]),
            port=int(api["port"]),
            max_simultaneous_analyses=int(api["max_simultaneous_analyses"]),
            max_finished_analyses=int(api["max_finished_analyses"]),
            finished_analysis_minutes=float(api["finished_analysis_minutes"]),
        ),
        unmatched_warning_share=float(config["profile"]["unmatched_warning_share"]),
        catalog_path=data_directory / "catalog.sqlite",
        samples_directory=data_directory / "samples",
        population_directory=data_directory / "population",
        web_directory=WEB_DIRECTORY,
        analysis=load_analysis_config(),
    )


def load_analysis_config(
    path: Path = ANALYSIS_CONFIG_PATH, traits_path: Path = TRAITS_CONFIG_PATH
) -> AnalysisConfig:
    with path.open("rb") as config_file, traits_path.open("rb") as traits_file:
        return parse_analysis_config(tomllib.load(config_file), tomllib.load(traits_file))


def _environment_value(name: str) -> str | None:
    if value := os.environ.get(name):
        return value
    if not ENVIRONMENT_FILE.is_file():
        return None
    for line in ENVIRONMENT_FILE.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() == name:
            return value.strip().strip("\"'") or None
    return None
