class KRSError(Exception):
    """Base exception polimorfik untuk seluruh error domain KRS."""

    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class KRSValidationError(KRSError):
    status_code: int = 400


class ForbiddenError(KRSError):
    status_code: int = 403


class KRSNotFoundError(KRSError):
    status_code: int = 404


class TransitionError(KRSError):
    status_code: int = 409


class KRSLockedError(KRSError):
    status_code: int = 409
