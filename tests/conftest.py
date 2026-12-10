from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Nenhum teste lê o data/ real nem o .env do autor
    data_directory = tmp_path / "data"
    monkeypatch.setenv("PERFIL_CINEFILO_DATA", str(data_directory))
    monkeypatch.setattr("perfil_cinefilo.settings.ENVIRONMENT_FILE", tmp_path / "ausente.env")
    monkeypatch.delenv("TMDB_READ_TOKEN", raising=False)
    return data_directory
