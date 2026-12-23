"""In-memory rate limiting. It works because Ship runs a single process."""

import ipaddress
import math
import time
from collections import OrderedDict
from collections.abc import Callable

from fastapi import Request


class RateLimiter:
    """A token bucket per key: `burst` at once, then one every `refill_seconds`."""

    def __init__(
        self,
        burst: int,
        refill_seconds: float,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._burst = burst
        self._refill = refill_seconds
        self._max_keys = max_keys
        self._clock = clock
        # key -> (tokens left, when that was true); least recently used first
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._buckets)

    def _tokens(self, key: str) -> float:
        tokens, at = self._buckets.get(key, (self._burst, self._clock()))
        return min(self._burst, tokens + (self._clock() - at) / self._refill)

    def retry_after(self, key: str) -> int:
        """Whole seconds until the key may try again, or 0 if it may now."""
        return max(0, math.ceil((1 - self._tokens(key)) * self._refill))

    def spend(self, key: str) -> None:
        self._buckets[key] = (max(0.0, self._tokens(key) - 1), self._clock())
        self._buckets.move_to_end(key)
        while len(self._buckets) > self._max_keys:
            self._buckets.popitem(last=False)


def client_key(request: Request) -> str:
    """The address to rate limit on.

    X-Real-IP is trusted because Ship publishes no port for this container:
    every request arrives through its nginx, which overwrites the header with
    the address it saw. If the app is ever exposed directly, clients could set
    this header themselves.
    """
    peer = request.client.host if request.client else "unknown"
    try:
        address = ipaddress.ip_address(request.headers.get("x-real-ip", "").strip() or peer)
    except ValueError:
        return peer
    if address.version == 6:
        # One IPv6 customer usually holds a whole /64.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)
