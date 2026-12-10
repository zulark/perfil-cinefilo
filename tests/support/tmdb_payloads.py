from typing import Any


def movie_payload(movie_id: int = 1398, **overrides: Any) -> dict[str, Any]:
    # Formato da resposta de /movie/{id}?append_to_response=credits,keywords,translations (dados sintéticos)
    payload: dict[str, Any] = {
        "adult": False,
        "id": movie_id,
        "title": "Stalker",
        "original_title": "Сталкер",
        "original_language": "ru",
        "release_date": "1979-05-25",
        "runtime": 162,
        "vote_count": 2100,
        "vote_average": 8.1,
        "popularity": 12.5,
        "poster_path": "/poster.jpg",
        "genres": [{"id": 878, "name": "Science Fiction"}, {"id": 18, "name": "Drama"}],
        "origin_country": ["SU"],
        "production_countries": [{"iso_3166_1": "SU", "name": "Soviet Union"}],
        "production_companies": [{"id": 1, "name": "Mosfilm", "origin_country": "SU"}],
        "credits": {
            "cast": [
                {"id": 10 + order, "name": f"Ator {order}", "gender": 2, "order": order} for order in range(7)
            ][::-1],
            "crew": [
                {"id": 100, "name": "Andrei Tarkovsky", "gender": 2, "job": "Director"},
                {"id": 100, "name": "Andrei Tarkovsky", "gender": 2, "job": "Screenplay"},
                {"id": 101, "name": "Alexander Knyazhinsky", "gender": 2, "job": "Director of Photography"},
                {"id": 102, "name": "Eduard Artemyev", "gender": 2, "job": "Original Music Composer"},
                {"id": 102, "name": "Eduard Artemyev", "gender": 2, "job": "Music"},
                {"id": 103, "name": "Arkady Strugatsky", "gender": 0, "job": "Writer"},
                {"id": 104, "name": "Pessoa da Edição", "gender": 1, "job": "Editor"},
            ],
        },
        "keywords": {"keywords": [{"id": 5, "name": "zone"}, {"id": 6, "name": "slow cinema"}]},
        "translations": {
            "translations": [
                {"iso_3166_1": "PT", "iso_639_1": "pt", "data": {"title": "Stalker (Portugal)"}},
                {"iso_3166_1": "BR", "iso_639_1": "pt", "data": {"title": "Stalker (Brasil)"}},
                {"iso_3166_1": "US", "iso_639_1": "en", "data": {"title": "Stalker"}},
            ]
        },
    }
    payload.update(overrides)
    return payload


def sparql_response(rows: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "results": {
            "bindings": [
                {name: {"type": "literal", "value": value} for name, value in row.items()} for row in rows
            ]
        }
    }
