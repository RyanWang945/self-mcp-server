"""Domain errors for the FRED MCP server."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class FredError(Exception):
    """Base class for structured FRED errors."""

    message: str
    code: str = "FRED_ERROR"
    retryable: bool = False
    endpoint: str | None = None
    status_code: int | None = None

    def __str__(self) -> str:
        return self.message


class FredConfigError(FredError):
    def __init__(self, message: str) -> None:
        super().__init__(message=message, code="FRED_CONFIG_ERROR", retryable=False)


class FredRequestError(FredError):
    def __init__(
        self,
        message: str,
        *,
        endpoint: str | None = None,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(
            message=message,
            code="FRED_REQUEST_ERROR",
            retryable=retryable,
            endpoint=endpoint,
            status_code=status_code,
        )


class FredRateLimitError(FredError):
    def __init__(self, message: str = "FRED API rate limit reached", *, endpoint: str | None = None) -> None:
        super().__init__(
            message=message,
            code="FRED_RATE_LIMIT",
            retryable=True,
            endpoint=endpoint,
            status_code=429,
        )


class FredNotFoundError(FredError):
    def __init__(self, message: str, *, endpoint: str | None = None, status_code: int | None = None) -> None:
        super().__init__(
            message=message,
            code="FRED_NOT_FOUND",
            retryable=False,
            endpoint=endpoint,
            status_code=status_code,
        )


class FredNoValidObservationError(FredError):
    def __init__(self, series_id: str, *, endpoint: str = "series/observations") -> None:
        super().__init__(
            message=f"No valid non-null observation found for series '{series_id}'.",
            code="FRED_NO_VALID_OBSERVATION",
            retryable=False,
            endpoint=endpoint,
        )


class FredResponseError(FredError):
    def __init__(self, message: str, *, endpoint: str | None = None) -> None:
        super().__init__(
            message=message,
            code="FRED_RESPONSE_ERROR",
            retryable=False,
            endpoint=endpoint,
        )


class FredLimitTooLargeError(FredError):
    def __init__(self, limit: int, max_limit: int, *, endpoint: str = "series/observations") -> None:
        super().__init__(
            message=f"limit={limit} exceeds max_limit={max_limit}.",
            code="FRED_LIMIT_TOO_LARGE",
            retryable=False,
            endpoint=endpoint,
        )
