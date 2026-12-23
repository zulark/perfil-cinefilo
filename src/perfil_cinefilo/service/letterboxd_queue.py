import threading
import time
from collections.abc import Callable

import httpx

Clock = Callable[[], float]
Sleep = Callable[[float], None]


class LetterboxdQueue(httpx.BaseTransport):
    # Uma fila só para o Letterboxd: uma requisição por vez, com a pausa contada do fim da anterior.
    # Fica no transporte para valer para listas, RSS e redirecionamentos de todas as análises juntas
    def __init__(
        self,
        delay_seconds: float,
        transport: httpx.BaseTransport | None = None,
        clock: Clock = time.monotonic,
        sleep: Sleep = time.sleep,
    ) -> None:
        self._delay_seconds = delay_seconds
        self._transport = transport or httpx.HTTPTransport()
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._finished_at: float | None = None

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            if self._finished_at is not None:
                remaining = self._finished_at + self._delay_seconds - self._clock()
                if remaining > 0:
                    self._sleep(remaining)
            try:
                response = self._transport.handle_request(request)
                # O corpo também é lido na vez desta requisição
                response.read()
                return response
            finally:
                self._finished_at = self._clock()

    def close(self) -> None:
        self._transport.close()
