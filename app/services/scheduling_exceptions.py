from app.services.conflict_detector import Conflict


class SchedulingError(Exception):
    """Base exception polimorfik untuk modul Jadwal & Ruangan."""

    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code

    def body(self) -> dict:
        return {"detail": self.message}


class ScheduleNotFoundError(SchedulingError):
    status_code: int = 404


class ScheduleConflictError(SchedulingError):
    status_code: int = 409

    def __init__(self, conflicts: list[Conflict], message: str | None = None) -> None:
        self.conflicts = conflicts
        default_msg = (
            f"Terdeteksi {len(conflicts)} bentrok jadwal "
            f"({', '.join(sorted({c.type for c in conflicts}))})"
        )
        super().__init__(message or default_msg, status_code=409)

    def body(self) -> dict:
        return {
            "detail": self.message,
            "conflicts": [
                {"type": c.type, "affected": list(c.affected)} for c in self.conflicts
            ],
        }


class CapacityError(SchedulingError):
    status_code: int = 409
