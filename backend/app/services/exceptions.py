"""Domain service exceptions mapped cleanly to HTTP status codes in routers."""


class ServiceError(Exception):
    """Base domain error carrying an HTTP-compatible status code and safe message."""

    status_code: int = 400

    def __init__(self, detail: str, status_code: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(ServiceError):
    """Resource is missing, inactive, or inaccessible to the caller (`404`)."""

    status_code = 404


class ForbiddenError(ServiceError):
    """Authenticated caller lacks the required role for an accessible resource (`403`)."""

    status_code = 403


class ConflictError(ServiceError):
    """Operation conflicts with uniqueness or lifecycle invariants (`409`)."""

    status_code = 409


class UnprocessableError(ServiceError):
    """Request violates domain date, sequence, or biological validation (`422`)."""

    status_code = 422
