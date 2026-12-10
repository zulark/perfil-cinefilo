from collections import Counter

from perfil_cinefilo.analysis.breakdowns import Breakdown, top
from perfil_cinefilo.domain.library import RawLibrary
from perfil_cinefilo.enrich.films import FilmLoadReport
from perfil_cinefilo.texts.formatting import (
    format_date,
    format_decimal,
    format_duration,
    format_integer,
    format_stars,
)
from perfil_cinefilo.texts.messages import Messages

HISTOGRAM_WIDTH = 30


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
    lines += section(messages.render("cli.explore.countries"), top(film_breakdown.countries, limit))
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
