import logging
import secrets
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from perfil_cinefilo.domain.errors import ErrorCode, InputError
from perfil_cinefilo.domain.locale import Locale
from perfil_cinefilo.presentation.profile_json import ProfileJson
from perfil_cinefilo.service.pipeline import Stage, StageProgress, normalize_username
from perfil_cinefilo.service.versions import ENGINE_VERSION
from perfil_cinefilo.tmdb.client import TmdbAuthenticationError

PACKAGE_DIRECTORY = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)

Clock = Callable[[], float]
Analyze = Callable[[str, bool, StageProgress], Mapping[Locale, ProfileJson]]


class AnalysisStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class AnalysisSnapshot:
    identifier: str
    username: str
    locale: Locale
    status: AnalysisStatus
    stage: Stage
    done: int
    total: int | None
    profiles: Mapping[Locale, ProfileJson]
    failure: InputError | None


@dataclass(slots=True)
class _Job:
    identifier: str
    username: str
    locale: Locale
    refresh: bool
    status: AnalysisStatus = AnalysisStatus.RUNNING
    stage: Stage = Stage.FILMS
    done: int = 0
    total: int | None = None
    profiles: Mapping[Locale, ProfileJson] = field(default_factory=lambda: {})
    failure: InputError | None = None
    finished_at: float = 0.0


class AnalysisJobs:
    # Tarefas em memória (ADR-016), uma thread por análise. Somem com o processo, e tudo bem:
    # a lista já baixada fica em disco e a segunda tentativa é rápida
    def __init__(
        self,
        analyze: Analyze,
        max_simultaneous: int,
        max_finished: int,
        finished_lifetime_seconds: float,
        clock: Clock = time.monotonic,
    ) -> None:
        self._analyze = analyze
        self._max_simultaneous = max_simultaneous
        self._max_finished = max_finished
        self._finished_lifetime_seconds = finished_lifetime_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._jobs: dict[str, _Job] = {}

    def start(self, username: str, locale: Locale, refresh: bool = False) -> AnalysisSnapshot:
        username = normalize_username(username)
        with self._lock:
            self._discard_old_jobs()
            running = [job for job in self._jobs.values() if job.status is AnalysisStatus.RUNNING]
            for job in running:
                if job.username == username:
                    return _snapshot(job)
            if len(running) >= self._max_simultaneous:
                raise InputError(ErrorCode.TOO_MANY_ANALYSES)
            job = _Job(secrets.token_urlsafe(12), username, locale, refresh)
            self._jobs[job.identifier] = job
            snapshot = _snapshot(job)
        # Daemon para o Ctrl+C no servidor não esperar uma coleta de minutos: páginas e filmes são
        # gravados um a um, de forma atômica, e a próxima análise continua dali
        threading.Thread(target=self._run, args=(job,), name="analysis", daemon=True).start()
        return snapshot

    def get(self, identifier: str) -> AnalysisSnapshot:
        with self._lock:
            self._discard_old_jobs()
            job = self._jobs.get(identifier)
            if job is None:
                raise InputError(ErrorCode.ANALYSIS_NOT_FOUND)
            return _snapshot(job)

    def _run(self, job: _Job) -> None:
        started_at = stage_started_at = self._clock()
        stage_seconds: dict[Stage, float] = {}
        profiles: Mapping[Locale, ProfileJson] = {}
        failure: InputError | None = None

        def on_progress(stage: Stage, done: int, total: int | None) -> None:
            nonlocal stage_started_at
            if stage is not job.stage:
                now = self._clock()
                stage_seconds[job.stage] = now - stage_started_at
                stage_started_at = now
            with self._lock:
                job.stage, job.done, job.total = stage, done, total

        try:
            profiles = self._analyze(job.username, job.refresh, on_progress)
        except InputError as error:
            failure = error
        except TmdbAuthenticationError:
            failure = InputError(ErrorCode.CATALOG_ACCESS_DENIED)
        except Exception as error:
            # RN-83: a mensagem e o traceback podem citar usuário ou filme, então só o lugar do erro
            logger.error("analysis broke error=%s at=%s", type(error).__name__, error_location(error))
            failure = InputError(ErrorCode.INTERNAL_ERROR)

        finished_at = self._clock()
        stage_seconds[job.stage] = finished_at - stage_started_at
        with self._lock:
            job.status = AnalysisStatus.FAILED if failure else AnalysisStatus.DONE
            job.profiles, job.failure, job.finished_at = profiles, failure, finished_at
        logger.info(
            "analysis finished result=%s films=%s seconds=%.1f stages=%s engine=%s",
            failure.code.value if failure else "done",
            _film_count(profiles),
            finished_at - started_at,
            ",".join(f"{stage.value}:{seconds:.1f}" for stage, seconds in stage_seconds.items()),
            ENGINE_VERSION,
        )

    def _discard_old_jobs(self) -> None:
        finished = sorted(
            (job for job in self._jobs.values() if job.status is not AnalysisStatus.RUNNING),
            key=lambda job: job.finished_at,
            reverse=True,
        )
        oldest_allowed = self._clock() - self._finished_lifetime_seconds
        for position, job in enumerate(finished):
            if position >= self._max_finished or job.finished_at < oldest_allowed:
                del self._jobs[job.identifier]


def _snapshot(job: _Job) -> AnalysisSnapshot:
    return AnalysisSnapshot(
        identifier=job.identifier,
        username=job.username,
        locale=job.locale,
        status=job.status,
        stage=job.stage,
        done=job.done,
        total=job.total,
        profiles=job.profiles,
        failure=job.failure,
    )


def _film_count(profiles: Mapping[Locale, ProfileJson]) -> int:
    return next((int(profile["coverage"]["matched"]) for profile in profiles.values()), 0)


def error_location(error: BaseException) -> str:
    # O último quadro dentro do projeto: diz onde quebrou sem levar nenhum valor junto
    frames = traceback.extract_tb(error.__traceback__)
    own = [frame for frame in frames if PACKAGE_DIRECTORY in Path(frame.filename).parents] or frames
    return f"{Path(own[-1].filename).name}:{own[-1].lineno}:{own[-1].name}" if own else "?"
