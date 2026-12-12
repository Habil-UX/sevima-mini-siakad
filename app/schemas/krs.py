from datetime import time

from pydantic import BaseModel, ConfigDict, Field

from app.models.krs import KRSStatus


class CourseActionRequest(BaseModel):
    nim: str = Field(..., min_length=5, max_length=12, examples=["2026001-0001"])
    semester: str = Field(..., pattern=r"^\d{5}$", examples=["20252"])
    kode_mk: str = Field(..., min_length=2, max_length=20, examples=["IF101"])


class MatakuliahResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kode_mk: str
    nama: str
    sks: int
    hari: int
    jam_mulai: time
    jam_selesai: time


class KRSDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kode_mk: str
    nilai: str | None = None
    matakuliah: MatakuliahResponse


class KRSResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nim: str
    semester: str
    status: KRSStatus
    dosen_pa_id: int | None = None
    total_sks: int = 0
    details: list[KRSDetailResponse] = []


class ValidationIssueResponse(BaseModel):
    ok: bool
    message: str


class KRSValidationResponse(BaseModel):
    nim: str
    semester: str
    valid: bool
    total_sks: int
    errors: list[str]
