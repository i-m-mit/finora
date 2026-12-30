"""Only the current in-memory session holds an unwrapped database key."""

import secrets
import time
from threading import RLock


class Session:
    def __init__(self) -> None:
        self.mutex = RLock()
        self.csrf = secrets.token_urlsafe()
        self.failures = 0
        self.retry_at = 0.0
        self.lock()

    def lock(self) -> None:
        self.token = ""
        self.key: bytes | None = None
        self.deadline = 0.0

    def begin(self, key: bytes, minutes: int) -> str:
        self.failures = 0
        self.retry_at = 0
        self.key = key
        self.token = secrets.token_urlsafe()
        self.touch(minutes)
        return self.token

    def expire(self) -> None:
        with self.mutex:
            if self.key and time.monotonic() >= self.deadline:
                self.lock()

    def valid(self, token: str) -> bool:
        self.expire()
        return self.key is not None and secrets.compare_digest(
            self.token.encode(), token.encode()
        )

    def touch(self, minutes: int) -> None:
        self.deadline = time.monotonic() + minutes * 60

    def failed(self) -> None:
        self.failures += 1
        if self.failures >= 4:
            self.retry_at = time.monotonic() + min(60, 2 ** min(6, self.failures - 4))
