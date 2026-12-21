"""Normalized provider error taxonomy."""

class ProviderError(RuntimeError):
    """Non-retryable provider request or response failure."""


class ProviderRateLimited(ProviderError):
    """Provider returned HTTP 429; callers may retry with backoff."""


class ProviderUnavailable(ProviderError):
    """Provider timed out or returned a transient server failure."""


class ContentBlocked(ProviderError):
    """Provider refused a request for safety or policy reasons."""
