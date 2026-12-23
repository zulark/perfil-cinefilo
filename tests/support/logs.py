import logging

import pytest

OBSERVED_PACKAGES = ("perfil_cinefilo", "httpx", "httpcore")


def listen_to_every_log(caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    # O import-linter reconfigura o logging e desliga os loggers que já existiam; sem religar tudo,
    # um teste que procura segredos no log passaria só porque o log está vazio
    for name, logger in list(logging.root.manager.loggerDict.items()):
        if isinstance(logger, logging.Logger) and name.partition(".")[0] in OBSERVED_PACKAGES:
            monkeypatch.setattr(logger, "disabled", False)
            logger.setLevel(logging.NOTSET)
    caplog.set_level(logging.DEBUG)
