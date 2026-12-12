from typing import Protocol


class PresensiPort(Protocol):
    """
    Port (Dependency Inversion Principle) untuk mengecek persentase kehadiran mahasiswa.
    Di Minggu 9-10 menggunakan DictPresensiStub; di Minggu 12 dapat ditukar dengan
    implementasi modul Presensi QR nyata tanpa mengubah GradeService.
    """

    def persentase(self, nim: str, kelas_id: int) -> float: ...


class DictPresensiStub:
    """Stub presensi berbasis dictionary {(nim, kelas_id): persentase}."""

    def __init__(
        self,
        data: dict[tuple[str, int], float] | None = None,
        default_percentage: float = 100.0,
    ) -> None:
        self._data: dict[tuple[str, int], float] = dict(data) if data else {}
        self._default = default_percentage

    def set_persentase(self, nim: str, kelas_id: int, value: float) -> None:
        self._data[(nim, kelas_id)] = value

    def persentase(self, nim: str, kelas_id: int) -> float:
        return self._data.get((nim, kelas_id), self._default)
