from datetime import datetime

from pydantic import BaseModel, Field


class NilaiIn(BaseModel):
    huruf: str = Field(..., pattern=r"^[A-E]$", examples=["A"])
    reason: str | None = Field(default=None, max_length=500, examples=["Koreksi nilai UAS"])


class NilaiUpdateResponse(BaseModel):
    grade_id: int
    nim: str
    kelas_id: int
    kode_mk: str
    nilai: str
    changed: bool
    ipk: str


class IPSResponse(BaseModel):
    nim: str
    semester: str
    ips: str


class IPKResponse(BaseModel):
    nim: str
    ipk: str
    predikat: str


class GradeHistoryItemResponse(BaseModel):
    id: int
    grade_id: int
    nim: str
    semester: str
    kode_mk: str
    nama_mk: str
    nilai_lama: str | None
    nilai_baru: str
    changed_by: int
    nama_dosen: str
    changed_at: datetime
    reason: str | None


class TranscriptCourseItem(BaseModel):
    kode_mk: str
    nama_mk: str
    sks: int
    nilai: str
    bobot: str
    mutu: str
    lulus: bool


class TranscriptSemesterGroup(BaseModel):
    semester: str
    ips: str
    total_sks_semester: int
    courses: list[TranscriptCourseItem]


class TranscriptBiodata(BaseModel):
    nim: str
    nama_lengkap: str
    program_studi: str
    fakultas: str
    angkatan: int


class TranscriptSummary(BaseModel):
    total_sks_lulus: int
    ipk: str
    predikat: str


class TranscriptResponse(BaseModel):
    biodata: TranscriptBiodata
    semesters: list[TranscriptSemesterGroup]
    summary: TranscriptSummary
