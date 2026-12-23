from starlette.requests import Request

from app.ratelimit import RateLimiter, client_key


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_burst_then_refill():
    clock = Clock()
    limiter = RateLimiter(burst=2, refill_seconds=5, clock=clock)
    for _ in range(2):
        assert limiter.retry_after("a") == 0
        limiter.spend("a")
    assert limiter.retry_after("a") == 5
    assert limiter.retry_after("b") == 0
    clock.now = 5
    assert limiter.retry_after("a") == 0


def test_memory_is_bounded():
    limiter = RateLimiter(burst=2, refill_seconds=5, max_keys=100)
    for number in range(1000):
        limiter.spend(str(number))
    assert len(limiter) == 100


def key(peer, real_ip=None):
    headers = [(b"x-real-ip", real_ip.encode())] if real_ip else []
    return client_key(Request({"type": "http", "client": (peer, 1), "headers": headers}))


def test_client_key():
    assert key("172.18.0.3", "198.51.100.7") == "198.51.100.7"
    assert key("172.18.0.3") == "172.18.0.3"
    assert key("172.18.0.3", "nonsense") == "172.18.0.3"
    assert key("172.18.0.3", "2001:db8::1") == key("172.18.0.3", "2001:db8::2")
