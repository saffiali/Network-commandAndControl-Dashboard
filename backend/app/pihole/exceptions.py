"""Structured exceptions for Pi-hole v6 API interactions."""

from __future__ import annotations


class PiHoleError(Exception):
    """Base error raised when communicating with Pi-hole v6."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class PiHoleNotConfiguredError(PiHoleError):
    """Raised when Pi-hole credentials or base URL have not been configured yet."""

    def __init__(
        self,
        message: str = "Pi-hole connection is not configured yet. Enter your Pi-hole password in Settings.",
    ) -> None:
        super().__init__(message, status_code=503)


class PiHoleAuthError(PiHoleError):
    """Raised when Pi-hole rejects authentication (401/403)."""

    def __init__(
        self,
        message: str = "Pi-hole authentication failed. Verify your Pi-hole web or app password.",
    ) -> None:
        super().__init__(message, status_code=401)


class PiHoleTransientError(PiHoleError):
    """Raised on retryable network/5xx errors so tenacity can back off cleanly."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message, status_code=status_code)
