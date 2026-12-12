from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field

from app.models.krs import KRSStatus


class CourseActionRequest(BaseModel):
    nim: str = Field(..., min_length=5, max_length=12, examples=["2026001-0001"])
    semester: str = Field(..., pattern=r"^\d{5}$", examples=["20252"])
    kode_mk: str = Field(..., min_length=2, max_length=20, examples=["IF101"])


class ApproveKRSRequest(BaseModel):
    dosen_pa_id: int = Field(..., gt=0, examples=[101])
    version: int | None = Field(default=None, ge=1, examples=[1])


class ReviseKRSRequest(BaseModel):
    dosen_pa_id: int = Field(..., gt=0, examples=[101])
    catatan: str = Field(..., min_length=3, max_length=500, examples=["Kurangi 1 MK pilihan"])
    version: int | None = Field(default=None, ge=1, examples=[1])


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
    version: int = 1
    submitted_at: datetime | None = None
    approved_at: datetime | None = None
    catatan_revisi: str | None = None
    total_sks: int = 0
    details: list[KRSDetailResponse] = []


class KRSValidationResponse(BaseModel):
    nim: str
    semester: str
    valid: bool
    total_sks: int
    errors: list[str]


class RecommendCourseItem(BaseModel):
    kode_mk: str = Field(..., examples=["IF101"])
    is_wajib: bool = Field(default=True, examples=[True])


class RecommendKRSRequest(BaseModel):
    courses: list[RecommendCourseItem] = Field(..., min_length=1)
    max_sks: int = Field(default=24, ge=1, le=24)


class RecommendKRSResponse(BaseModel):
    recommended_courses: list[MatakuliahResponse]
    total_sks: int
    mandatory_count: int
    skipped_kode_mk: list[str]
