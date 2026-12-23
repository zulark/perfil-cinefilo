import asyncio
import threading
import time
from collections.abc import Awaitable, Callable

Sleep = Callable[[float], Awaitable[None]]
Clock = Callable[[], float]


class RateLimiter:
    # Balde de fichas: até `rate` requisições por segundo, com rajadas do mesmo tamanho.
    # Quem chega com o balde vazio reserva a próxima ficha e espera por ela, então o limite
    # vale também entre análises simultâneas, cada uma na sua thread e no seu event loop
    def __init__(self, rate: float, clock: Clock = time.monotonic, sleep: Sleep = asyncio.sleep) -> None:
        self._rate = rate
        self._capacity = max(1.0, rate)
        self._tokens = self._capacity
        self._clock = clock
        self._sleep = sleep
        self._updated_at = clock()
        self._lock = threading.Lock()

    async def acquire(self) -> None:
        with self._lock:
            now = self._clock()
            self._tokens = min(self._capacity, self._tokens + (now - self._updated_at) * self._rate) - 1
            self._updated_at = now
            wait = -self._tokens / self._rate
        if wait > 0:
            await self._sleep(wait)
