class CUNYError(Exception):
    """Base class for all CUNY library errors."""


class LoginException(CUNYError):
    """Base exception for login-related errors."""


class CUNYfirstDownException(CUNYError):
    """Exception raised when the CUNYfirst portal is down."""


class ServiceAuthError(LoginException):
    """Raised when a service-level authentication attempt fails."""


class BrightspaceError(CUNYError):
    """Brightspace-specific auth failure."""


class ScheduleBuilderError(CUNYError):
    """ScheduleBuilder-specific failure."""


class APIError(CUNYError):
    """Generic API-level failure (non-auth)."""


class NotFoundError(APIError):
    """Resource not found (404-like)."""


__all__ = [
    "CUNYError",
    "LoginException",
    "CUNYfirstDownException",
    "ServiceAuthError",
    "BrightspaceError",
    "ScheduleBuilderError",
    "APIError",
    "NotFoundError",
]
