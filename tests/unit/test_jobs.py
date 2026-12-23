import threading
import time
from collections.abc import Callable

import pytest

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.service.jobs import AnalysisJobs, AnalysisSnapshot, AnalysisStatus, Analyze
from perfil_cinefilo.service.pipeline import Stage
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError
from support.logs import listen_to_every_log

WAIT_SECONDS = 10.0


class ControlledAnalysis:
    # Análise falsa que para no meio até o teste liberar
    def __init__(self) -> None:
        self.release = threading.Event()
        self.usernames: list[str] = []

    def __call__(self, username: str, refresh: bool, on_progress: Callable[..., None]):
        self.usernames.append(username)
        on_progress(Stage.FILMS, 3, None)
        assert self.release.wait(WAIT_SECONDS)
        on_progress(Stage.READING, 0, None)
        return {locale: {"username": username, "coverage": {"matched": 60}} for locale in Locale}


def jobs_with(
    analyze: Analyze,
    max_simultaneous: int = 2,
    max_finished: int = 10,
    lifetime: float = 60.0,
    clock: Callable[[], float] = time.monotonic,
) -> AnalysisJobs:
    return AnalysisJobs(analyze, max_simultaneous, max_finished, lifetime, clock)


def wait_until(condition: Callable[[], bool]) -> None:
    limit = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < limit, "a análise não chegou ao estado esperado"
        time.sleep(0.005)


def wait_for_end(jobs: AnalysisJobs, identifier: str) -> AnalysisSnapshot:
    wait_until(lambda: jobs.get(identifier).status is not AnalysisStatus.RUNNING)
    return jobs.get(identifier)


def finished_job(jobs: AnalysisJobs, username: str) -> AnalysisSnapshot:
    return wait_for_end(jobs, jobs.start(username, Locale.PORTUGUESE).identifier)


def test_a_job_runs_reports_progress_and_ends_with_the_profile():
    analysis = ControlledAnalysis()
    jobs = jobs_with(analysis)

    started = jobs.start("Pessoa_Teste", Locale.ENGLISH)
    wait_until(lambda: jobs.get(started.identifier).done == 3)
    running = jobs.get(started.identifier)
    analysis.release.set()
    finished = wait_for_end(jobs, started.identifier)

    assert started.status is AnalysisStatus.RUNNING
    assert started.username == "pessoa_teste"
    assert (running.stage, running.total, dict(running.profiles)) == (Stage.FILMS, None, {})
    assert finished.status is AnalysisStatus.DONE
    assert finished.stage is Stage.READING
    assert finished.locale is Locale.ENGLISH
    assert set(finished.profiles) == set(Locale)
    assert finished.failure is None


def test_the_same_username_reuses_the_running_job_whatever_the_case():
    analysis = ControlledAnalysis()
    jobs = jobs_with(analysis)

    first = jobs.start("pessoa_teste", Locale.PORTUGUESE)
    second = jobs.start("PESSOA_teste ", Locale.PORTUGUESE)
    analysis.release.set()
    wait_for_end(jobs, first.identifier)
    third = jobs.start("pessoa_teste", Locale.PORTUGUESE)
    wait_for_end(jobs, third.identifier)

    assert second.identifier == first.identifier
    assert third.identifier != first.identifier
    assert analysis.usernames == ["pessoa_teste", "pessoa_teste"]


def test_the_limit_of_simultaneous_jobs_is_a_clear_error_and_frees_up():
    analysis = ControlledAnalysis()
    jobs = jobs_with(analysis, max_simultaneous=2)
    first = jobs.start("pessoa_um", Locale.PORTUGUESE)
    jobs.start("pessoa_dois", Locale.PORTUGUESE)

    with pytest.raises(InputError) as raised:
        jobs.start("pessoa_tres", Locale.PORTUGUESE)
    analysis.release.set()
    wait_for_end(jobs, first.identifier)

    assert raised.value.code is ErrorCode.TOO_MANY_ANALYSES
    assert finished_job(jobs, "pessoa_tres").status is AnalysisStatus.DONE


@pytest.mark.parametrize("username", ["", "a", "nome com espaço", "../segredo", "..", "nome_grande_demais_"])
def test_an_invalid_username_never_starts_a_job(username: str):
    analysis = ControlledAnalysis()
    jobs = jobs_with(analysis)

    with pytest.raises(InputError) as raised:
        jobs.start(username, Locale.PORTUGUESE)

    assert raised.value.code is ErrorCode.USERNAME_INVALID
    assert analysis.usernames == []


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (InputError(ErrorCode.PROFILE_NOT_FOUND), ErrorCode.PROFILE_NOT_FOUND),
        (TmdbAuthenticationError(), ErrorCode.CATALOG_ACCESS_DENIED),
        (RuntimeError("quebrou lendo pessoa_teste"), ErrorCode.INTERNAL_ERROR),
    ],
)
def test_every_failure_ends_the_job_with_a_code(error: Exception, expected: ErrorCode):
    def analyze(username: str, refresh: bool, on_progress: Callable[..., None]):
        raise error

    finished = finished_job(jobs_with(analyze), "pessoa_teste")

    assert finished.status is AnalysisStatus.FAILED
    assert finished.failure is not None and finished.failure.code is expected
    assert dict(finished.profiles) == {}


@pytest.mark.parametrize("stage", list(Stage))
def test_a_failed_job_says_in_which_stage_it_stopped(stage: Stage):
    def analyze(username: str, refresh: bool, on_progress: Callable[..., None]):
        for reached in Stage:
            on_progress(reached, 0, None)
            if reached is stage:
                raise InputError(ErrorCode.CATALOG_UNAVAILABLE)
        return {}

    finished = finished_job(jobs_with(analyze), "pessoa_teste")

    assert (finished.status, finished.stage) == (AnalysisStatus.FAILED, stage)
    assert finished.failure is not None and finished.failure.code is ErrorCode.CATALOG_UNAVAILABLE


def test_rn83_an_unexpected_error_is_logged_without_its_message(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
):
    listen_to_every_log(caplog, monkeypatch)

    def analyze(username: str, refresh: bool, on_progress: Callable[..., None]):
        raise FileNotFoundError(f"C:/dados/{username}/page-001.html")

    finished_job(jobs_with(analyze), "pessoa_teste")
    wait_until(lambda: "analysis finished" in caplog.text)

    assert "FileNotFoundError" in caplog.text
    assert "result=internal_error" in caplog.text
    assert "pessoa_teste" not in caplog.text


def test_finished_jobs_expire_and_the_oldest_leave_first():
    now = 1000.0

    def analyze(username: str, refresh: bool, on_progress: Callable[..., None]):
        return {}

    jobs = jobs_with(analyze, max_finished=2, lifetime=60, clock=lambda: now)
    identifiers = []
    for username in ("pessoa_um", "pessoa_dois", "pessoa_tres"):
        identifiers.append(finished_job(jobs, username).identifier)
        now += 1

    def is_gone(identifier: str) -> bool:
        try:
            jobs.get(identifier)
        except InputError as error:
            return error.code is ErrorCode.ANALYSIS_NOT_FOUND
        return False

    assert [is_gone(identifier) for identifier in identifiers] == [True, False, False]
    now += 60
    assert all(is_gone(identifier) for identifier in identifiers)


def test_a_running_job_never_expires():
    now = 0.0
    analysis = ControlledAnalysis()
    jobs = jobs_with(analysis, max_finished=0, lifetime=1, clock=lambda: now)

    started = jobs.start("pessoa_teste", Locale.PORTUGUESE)
    now = 1_000.0

    assert jobs.get(started.identifier).status is AnalysisStatus.RUNNING
    analysis.release.set()
