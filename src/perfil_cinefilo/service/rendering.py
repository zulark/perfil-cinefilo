from collections.abc import Mapping
from functools import cache

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.presentation.profile_json import Coverage, ProfileJson, Versions, profile_to_json
from perfil_cinefilo.service.pipeline import Analysis, AnalysisPipeline, StageProgress
from perfil_cinefilo.service.versions import ENGINE_VERSION, TEXTS_VERSION
from perfil_cinefilo.texts.bank import TextBank, load_text_bank
from perfil_cinefilo.texts.findings import render_finding
from perfil_cinefilo.texts.formatting import format_integer
from perfil_cinefilo.texts.reading import render_portrait


@cache
def text_bank(locale: Locale) -> TextBank:
    return load_text_bank(locale)


def render_profile(analysis: Analysis, locale: Locale, unmatched_warning_share: float) -> ProfileJson:
    # Só texto e formato: trocar de idioma não coleta nem recalcula nada
    bank = text_bank(locale)
    profile = analysis.profile
    library = profile.library
    coverage = Coverage(
        films=len(library.films) + library.unmatched_count,
        matched=len(library.films),
        unmatched=library.unmatched_count,
        rated=len(library.ratings),
    )
    fingerprint = profile.portrait.fingerprint
    return profile_to_json(
        profile,
        render_portrait(profile.portrait, bank),
        [render_finding(item, bank, fingerprint) for item in profile.selected],
        bank,
        analysis.photos,
        coverage,
        Versions(engine=ENGINE_VERSION, population=profile.population_version, texts=TEXTS_VERSION),
        _warnings(coverage, analysis.reference_failed, bank, unmatched_warning_share),
    )


def analyze_in_every_locale(
    pipeline: AnalysisPipeline, username: str, refresh: bool, on_progress: StageProgress
) -> Mapping[Locale, ProfileJson]:
    # Guardar os dois idiomas prontos pesa menos que guardar a biblioteca inteira para refazer depois
    analysis = pipeline.analyze(username, refresh=refresh, on_progress=on_progress)
    share = pipeline.settings.unmatched_warning_share
    return {locale: render_profile(analysis, locale, share) for locale in Locale}


def _warnings(
    coverage: Coverage, reference_failed: bool, bank: TextBank, unmatched_warning_share: float
) -> list[str]:
    warnings: list[str] = []
    # RN-14
    if coverage.unmatched > unmatched_warning_share * coverage.films:
        count = format_integer(coverage.unmatched, bank.locale)
        warnings.append(bank.messages.render("warnings.unmatched_films", count=count))
    if reference_failed:
        warnings.append(bank.messages.render_error(InputError(ErrorCode.REFERENCE_UNAVAILABLE)))
    return warnings
