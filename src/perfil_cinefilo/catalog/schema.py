SCHEMA = """
CREATE TABLE IF NOT EXISTS movie (
    id INTEGER PRIMARY KEY,
    original_title TEXT NOT NULL,
    title_portuguese TEXT,
    title_english TEXT,
    original_language TEXT,
    release_year INTEGER,
    runtime INTEGER,
    vote_count INTEGER NOT NULL,
    vote_average REAL,
    popularity REAL,
    poster_path TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS movie_unavailable (
    id INTEGER PRIMARY KEY,
    reason TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS movie_genre (
    movie_id INTEGER NOT NULL REFERENCES movie (id) ON DELETE CASCADE,
    genre_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (movie_id, genre_id)
);
CREATE TABLE IF NOT EXISTS movie_country (
    movie_id INTEGER NOT NULL REFERENCES movie (id) ON DELETE CASCADE,
    country_code TEXT NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (movie_id, country_code)
);
CREATE TABLE IF NOT EXISTS keyword (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS movie_keyword (
    movie_id INTEGER NOT NULL REFERENCES movie (id) ON DELETE CASCADE,
    keyword_id INTEGER NOT NULL REFERENCES keyword (id),
    position INTEGER NOT NULL,
    PRIMARY KEY (movie_id, keyword_id)
);
CREATE TABLE IF NOT EXISTS company (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS movie_company (
    movie_id INTEGER NOT NULL REFERENCES movie (id) ON DELETE CASCADE,
    company_id INTEGER NOT NULL REFERENCES company (id),
    position INTEGER NOT NULL,
    PRIMARY KEY (movie_id, company_id)
);
CREATE TABLE IF NOT EXISTS person (id INTEGER PRIMARY KEY, name TEXT NOT NULL, gender TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS movie_person (
    movie_id INTEGER NOT NULL REFERENCES movie (id) ON DELETE CASCADE,
    person_id INTEGER NOT NULL REFERENCES person (id),
    role TEXT NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (movie_id, person_id, role)
);
CREATE INDEX IF NOT EXISTS movie_person_by_person ON movie_person (person_id, role);
CREATE TABLE IF NOT EXISTS wikidata_entity (
    qid TEXT PRIMARY KEY,
    label_portuguese TEXT,
    label_english TEXT
);
CREATE TABLE IF NOT EXISTS movie_wikidata (
    movie_id INTEGER PRIMARY KEY,
    wikidata_id TEXT,
    checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS movie_movement (
    movie_id INTEGER NOT NULL,
    movement_qid TEXT NOT NULL REFERENCES wikidata_entity (qid),
    PRIMARY KEY (movie_id, movement_qid)
);
CREATE TABLE IF NOT EXISTS movie_award (
    movie_id INTEGER NOT NULL,
    award_qid TEXT NOT NULL REFERENCES wikidata_entity (qid),
    PRIMARY KEY (movie_id, award_qid)
);
CREATE TABLE IF NOT EXISTS person_wikidata (
    person_id INTEGER PRIMARY KEY,
    wikidata_id TEXT,
    checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS person_movement (
    person_id INTEGER NOT NULL,
    movement_qid TEXT NOT NULL REFERENCES wikidata_entity (qid),
    PRIMARY KEY (person_id, movement_qid)
);
CREATE TABLE IF NOT EXISTS movement_period (
    qid TEXT PRIMARY KEY REFERENCES wikidata_entity (qid),
    start_year INTEGER,
    end_year INTEGER
);
CREATE TABLE IF NOT EXISTS movement_country (
    qid TEXT NOT NULL REFERENCES wikidata_entity (qid),
    country_code TEXT NOT NULL,
    PRIMARY KEY (qid, country_code)
);
CREATE TABLE IF NOT EXISTS letterboxd_film (
    slug TEXT PRIMARY KEY,
    tmdb_id INTEGER,
    checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS person_photo (
    person_id INTEGER PRIMARY KEY,
    photo_path TEXT,
    checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
