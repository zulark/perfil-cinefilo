import statistics
from collections import Counter
from collections.abc import Sequence

from perfil_cinefilo.analysis.axes import Absence, AxisReading
from perfil_cinefilo.analysis.breakdowns import Breakdown, top
from perfil_cinefilo.analysis.calibration import UNTITLED, CalibrationResult
from perfil_cinefilo.analysis.config import AnalysisConfig
from perfil_cinefilo.analysis.engine import Profile
from perfil_cinefilo.analysis.population import Population
from perfil_cinefilo.domain.library import RawLibrary
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.domain.portrait import Temperament
from perfil_cinefilo.enrich.films import FilmLoadReport
from perfil_cinefilo.texts.bank import TextBank
from perfil_cinefilo.texts.findings import render_finding
from perfil_cinefilo.texts.formatting import (
    format_date,
    format_decimal,
    format_duration,
    format_integer,
    format_stars,
)
from perfil_cinefilo.texts.messages import Messages
from perfil_cinefilo.texts.reading import render_portrait

HISTOGRAM_WIDTH = 30
PORTRAITS_LISTED = 12


def library_summary(library: RawLibrary, messages: Messages, title: str) -> str:
    locale = messages.locale

    def count(value: int) -> str:
        return format_integer(value, locale)

    lines = [title, ""]
    if library.username:
        lines.append(messages.render("cli.summary.username", username=library.username))
    else:
        lines.append(messages.render("cli.summary.no_username"))
    rewatches = sum(1 for viewing in library.viewings if viewing.rewatch)
    lines += [
        messages.render("cli.summary.watched", count=count(len(library.watched))),
        messages.render("cli.summary.rated", count=count(len(library.ratings))),
        messages.render(
            "cli.summary.viewings", count=count(len(library.viewings)), rewatches=count(rewatches)
        ),
        messages.render("cli.summary.reviews", count=count(len(library.reviews))),
        messages.render("cli.summary.watchlist", count=count(len(library.watchlist))),
        messages.render("cli.summary.liked", count=count(len(library.liked))),
    ]
    total_favorites = len(library.favorites) + library.unresolved_favorites
    if total_favorites:
        lines.append(
            messages.render("cli.summary.favorites", resolved=len(library.favorites), total=total_favorites)
        )

    dates = sorted(viewing.watched_on for viewing in library.viewings if viewing.watched_on)
    if dates:
        lines.append(
            messages.render(
                "cli.summary.period", first=format_date(dates[0], locale), last=format_date(dates[-1], locale)
            )
        )
    else:
        lines.append(messages.render("cli.summary.no_period"))

    histogram = Counter(rating.rating for rating in library.ratings)
    if histogram:
        lines += ["", messages.render("cli.summary.ratings_title")]
        largest = max(histogram.values())
        for rating in sorted(histogram, reverse=True):
            bar = "█" * max(1, round(histogram[rating] / largest * HISTOGRAM_WIDTH))
            lines.append(f"  {format_stars(rating):<6} {bar} {count(histogram[rating])}")
    return "\n".join(lines)


def exploration_report(
    username: str,
    total: int,
    report: FilmLoadReport,
    tmdb_requests: int,
    film_breakdown: Breakdown,
    messages: Messages,
    limit: int,
) -> str:
    locale = messages.locale

    def number(value: float) -> str:
        return (
            format_integer(round(value), locale)
            if float(value).is_integer()
            else format_decimal(value, locale)
        )

    def section(title: str, items: list[tuple[str, float]]) -> list[str]:
        if not items:
            return ["", title, f"  {messages.render('cli.explore.empty')}"]
        width = max(len(label) for label, _ in items)
        return ["", title, *(f"  {label:<{width}}  {number(value)}" for label, value in items)]

    lines = [
        messages.render("cli.explore.title", username=username),
        "",
        messages.render(
            "cli.explore.coverage",
            found=len(report.films),
            total=total,
            unavailable=len(report.unavailable),
            failed=len(report.failed),
        ),
        messages.render("cli.explore.requests", tmdb=tmdb_requests, wikidata=report.wikidata_checked),
    ]
    if report.wikidata_failed:
        lines.append(messages.render("cli.explore.wikidata_failed"))
    lines.append(
        messages.render(
            "cli.explore.films", features=film_breakdown.feature_count, shorts=film_breakdown.short_count
        )
    )
    if film_breakdown.median_year is not None:
        lines.append(messages.render("cli.explore.median_year", year=round(film_breakdown.median_year)))
    if film_breakdown.median_runtime is not None:
        lines.append(
            messages.render(
                "cli.explore.median_runtime",
                runtime=format_duration(round(film_breakdown.median_runtime), locale),
            )
        )

    genre_names = {
        key.removeprefix("genres."): value
        for key, value in messages.entries.items()
        if key.startswith("genres.")
    }
    lines += section(
        messages.render("cli.explore.genres"),
        [
            (genre_names.get(str(genre), str(genre)), value)
            for genre, value in top(film_breakdown.genres, limit)
        ],
    )
    lines += section(
        messages.render("cli.explore.decades"),
        [(f"{decade}s", value) for decade, value in sorted(film_breakdown.decades.items())],
    )
    lines += section(
        messages.render("cli.explore.countries"),
        [
            (messages.entries.get(f"countries.{code}", code), value)
            for code, value in top(film_breakdown.countries, limit)
        ],
    )
    lines += section(messages.render("cli.explore.languages"), top(film_breakdown.languages, limit))
    lines += section(
        messages.render("cli.explore.directors"),
        [(person.name, value) for person, value in top(film_breakdown.directors, limit)],
    )
    lines += section(
        messages.render(
            "cli.explore.movements", covered=film_breakdown.with_wikidata, total=len(report.films)
        ),
        [(entity.label(locale), value) for entity, value in top(film_breakdown.movements, limit)],
    )
    lines += section(
        messages.render("cli.explore.awards"),
        [(entity.label(locale), value) for entity, value in top(film_breakdown.awards, limit)],
    )
    return "\n".join(lines)


def format_metric(metric: str, value: float, locale: Locale) -> str:
    match metric:
        case "median_release_year":
            return str(round(value))
        case "median_runtime":
            return format_duration(round(value), locale)
        case "non_english_share" | "tender_share" | "adrenaline_share" | "director_loyalty_share":
            return f"{format_decimal(value * 100, locale, places=0)}%"
        case "median_log_votes":
            return format_integer(round(10**value - 1), locale)
        case "mean_rating":
            return f"{format_decimal(value, locale, places=2)}★"
        case _:
            return format_decimal(value, locale, places=2)


def axes_report(
    username: str, readings: Sequence[AxisReading], population: Population | None, messages: Messages
) -> str:
    locale = messages.locale
    lines: list[str] = []
    if population is not None:
        lines.append(
            messages.render(
                "cli.axes.title", username=username, version=population.version, profiles=population.profiles
            )
        )
    else:
        lines.append(messages.render("cli.axes.no_population"))
    lines.append("")
    ordered = sorted(readings, key=lambda reading: -(reading.strength or -1.0))
    for reading in ordered:
        name = messages.render(f"axes.{reading.axis}.name")
        value = reading.measurement.value
        if reading.absence is Absence.SMALL_SAMPLE or value is None:
            lines.append(
                messages.render(
                    "cli.axes.small_sample",
                    name=name,
                    sample=reading.measurement.sample_size,
                    minimum=reading.minimum,
                )
            )
        elif reading.percentile is None or reading.pole is None or reading.strength is None:
            lines.append(
                messages.render(
                    "cli.axes.not_calibrated", name=name, value=format_metric(reading.metric, value, locale)
                )
            )
        else:
            lines.append(
                messages.render(
                    "cli.axes.reading",
                    name=name,
                    value=format_metric(reading.metric, value, locale),
                    percentile=round(reading.percentile * 100),
                    pole=messages.render(f"axes.{reading.axis}.{reading.pole.value}"),
                    strength=format_decimal(reading.strength, locale, places=2),
                )
            )
    return "\n".join(lines)


def calibration_report(result: CalibrationResult, config: AnalysisConfig, bank: TextBank) -> str:
    messages, locale = bank.messages, bank.locale
    population = result.population
    lines = ["", messages.render("cli.calibrate.axis_title")]
    for definition in config.axes:
        distribution = population.metrics.get(definition.metric)
        name = messages.render(f"axes.{definition.axis}.name")
        if distribution is None:
            lines.append(f"  {name}: —")
            continue
        quantiles = distribution.quantiles
        lines.append(
            "  "
            + messages.render(
                "cli.calibrate.axis_line",
                name=name,
                sample=distribution.sample_size,
                p10=format_metric(definition.metric, quantiles[10], locale),
                p50=format_metric(definition.metric, quantiles[50], locale),
                p90=format_metric(definition.metric, quantiles[90], locale),
            )
        )
    lines += ["", messages.render("cli.calibrate.titles_title", profiles=population.profiles)]
    for key, count in sorted(result.titles.items(), key=lambda item: (-item[1], item[0])):
        share = count / population.profiles
        label = messages.render("titles.untitled") if key == UNTITLED else messages.render(f"axes.{key}")
        # RN-46: nenhum título acima de 12%, Sem Rótulo abaixo de 8%
        limit = 0.08 if key == UNTITLED else 0.12
        flag = " ⚠" if share > limit else ""
        lines.append(f"  {label}: {count} ({format_decimal(share * 100, locale, places=0)}%){flag}")

    def temperament_names(key: str) -> str:
        # "fear" ou o par "romance.fear"
        return " + ".join(bank.temperament_name(Temperament(part)) for part in key.split("."))

    for title, counts in (("leaders_title", result.leaders), ("conflicts_title", result.conflicts)):
        lines += ["", messages.render(f"cli.calibrate.{title}")]
        for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:PORTRAITS_LISTED]:
            label = (
                messages.render("cli.calibrate.no_conflict") if key == UNTITLED else temperament_names(key)
            )
            share = format_decimal(count / population.profiles * 100, locale, places=0)
            lines.append(f"  {label}: {count} ({share}%)")
    lines += ["", messages.render("cli.calibrate.detectors_title")]
    for detector, distribution in sorted(population.detectors.items(), key=lambda item: -item[1].fire_rate):
        rate = distribution.fire_rate
        # RN-58: acima de 50% virou horóscopo, abaixo de 0,5% nunca aparece
        flag = " ⚠" if rate > 0.5 or rate < 0.005 else ""
        lines.append(f"  {detector}: {format_decimal(rate * 100, locale, places=1)}%{flag}")
    lines += [
        "",
        messages.render(
            "cli.calibrate.eligible",
            median=format_decimal(result.median_eligible, locale),
            short=sum(1 for count in result.eligible_counts if count < config.scoring.short_profile_below),
            profiles=population.profiles,
        ),
        messages.render(
            "cli.calibrate.selected",
            median=format_decimal(statistics.median(result.selected_counts or (0,)), locale),
        ),
    ]
    return "\n".join(lines)


def profile_report(profile: Profile, bank: TextBank) -> str:
    messages = bank.messages
    text = render_portrait(profile.portrait, bank)
    lines = [text.persona, text.tagline]
    for paragraph in (*text.reading, text.verdict):
        lines += ["", paragraph]
    if profile.selected:
        fingerprint = profile.portrait.fingerprint
        lines += ["", messages.render("cli.analyze.findings_title")]
        lines += [f"• {render_finding(item, bank, fingerprint).text}" for item in profile.selected]
    if profile.short:
        eligible = sum(1 for item in profile.candidates if item.eligible)
        lines += ["", messages.render("cli.analyze.short", count=eligible)]
    if profile.population_version is None:
        lines += ["", messages.render("cli.analyze.provisional")]
    return _without_markup("\n".join(lines))


def explanation_report(profile: Profile, bank: TextBank) -> str:
    messages, locale, portrait = bank.messages, bank.locale, profile.portrait

    def percentage(share: float) -> str:
        return f"{format_decimal(share * 100, locale)}%"

    lines = ["", messages.render("cli.analyze.temperaments_title")]
    for reading in sorted(portrait.temperaments, key=lambda reading: -reading.level):
        lines.append(
            "  "
            + messages.render(
                "cli.analyze.temperament_line",
                name=bank.temperament_name(reading.temperament),
                level=format_decimal(reading.level, locale, places=2),
                share=percentage(reading.share),
                count=reading.film_count,
            )
        )
    lines += ["", messages.render("cli.analyze.traits_title")]
    for trait in portrait.traits:
        lines.append(
            "  "
            + messages.render(
                "cli.analyze.trait_line",
                name=bank.trait_name(trait.trait),
                trait=trait.trait,
                count=trait.film_count,
                share=percentage(trait.share),
                strength=format_decimal(trait.strength, locale, places=2),
            )
        )
    chosen = {id(item) for item in profile.selected}
    lines += ["", messages.render("cli.analyze.explain_title")]
    for item in profile.candidates:
        mark = "✓" if id(item) in chosen else "·" if item.eligible else "✗"
        lines.append(
            "  "
            + messages.render(
                "cli.analyze.explain_line",
                mark=mark,
                detector=item.finding.detector,
                surprise=format_decimal(item.surprise, locale, places=2),
                confidence=format_decimal(item.confidence, locale, places=2),
                score=format_decimal(item.score, locale, places=2),
                text=render_finding(item, bank, portrait.fingerprint).text,
            )
        )
    return _without_markup("\n".join(lines))


def _without_markup(text: str) -> str:
    # Asterisco que faz parte de um título já chega trocado pelo banco de textos
    return text.replace("*", "")
