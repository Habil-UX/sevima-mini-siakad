class GradeError(Exception):
    """Base exception polimorfik untuk modul Nilai & Transkrip."""

    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class GradeForbiddenError(GradeError):
    status_code: int = 403


class GradeNotFoundError(GradeError):
    status_code: int = 404


class AttendanceRequirementError(GradeError):
    status_code: int = 400


class AuditReasonRequiredError(GradeError):
    status_code: int = 400
