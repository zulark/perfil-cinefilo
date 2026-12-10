def grid_item(slug: str, display_name: str, rating: int | None = None, liked: bool = False) -> str:
    # Mesmo formato do li.griditem da lista pública de filmes (dados sintéticos)
    rating_span = f'<span class="rating -micro -darker rated-{rating}"> ★★★★ </span>' if rating else ""
    like_span = '<span class="like liked-micro has-icon icon-liked icon-16"><span class="icon"></span></span>'
    return (
        '<li class="griditem">'
        f'<div class="react-component" data-component-class="LazyPoster" data-item-name="{display_name}" '
        f'data-item-slug="{slug}" data-item-link="/film/{slug}/" '
        f'data-item-full-display-name="{display_name}">'
        f'<div class="poster film-poster"><img src="vazio.png" alt="{display_name}"/></div></div>'
        f'<p class="poster-viewingdata">{rating_span}{like_span if liked else ""}</p>'
        "</li>"
    )


def film_list_page(items: list[str], next_page: int | None = None) -> str:
    link = f'<a class="next" href="/pessoa/films/page/{next_page}/">Older</a>'
    pagination = f'<div class="paginate-nextprev">{link}</div>'
    return (
        "<html><body>"
        '<a class="item" href="/pessoa/films/by/your-interest-liked/">curtidos</a>'
        f'<ul class="grid">{"".join(items)}</ul>{pagination if next_page else ""}'
        "</body></html>"
    )
