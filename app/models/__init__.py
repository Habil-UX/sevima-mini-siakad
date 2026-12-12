from app.models.krs import (
    KRS,
    KRSDetail,
    KRSStatus,
    Matakuliah,
    SkalaNilai,
    prerequisite_table,
)
from app.models.pmb import (
    CalonMahasiswa,
    JalurMasuk,
    JalurMasukModel,
    NimCounter,
    ProgramStudi,
    StatusPendaftaran,
)

__all__ = [
    "ProgramStudi",
    "JalurMasukModel",
    "NimCounter",
    "CalonMahasiswa",
    "JalurMasuk",
    "StatusPendaftaran",
    "KRSStatus",
    "Matakuliah",
    "KRS",
    "KRSDetail",
    "SkalaNilai",
    "prerequisite_table",
]
