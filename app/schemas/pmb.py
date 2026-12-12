import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.pmb import JalurMasuk, StatusPendaftaran

INDONESIA_PHONE_REGEX = re.compile(r"^(\+62|62|0)8[1-9][0-9]{6,10}$")


class ProgramStudiResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kode: str
    nama: str
    fakultas: str


class JalurMasukResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama: str


class CalonMahasiswaCreate(BaseModel):
    nama_lengkap: str = Field(..., min_length=3, max_length=150, examples=["Budi Santoso"])
    email: EmailStr = Field(..., examples=["budi.santoso@example.com"])
    phone: str = Field(..., examples=["081234567890"])
    tanggal_lahir: date = Field(..., examples=["2005-05-15"])
    alamat: str = Field(..., min_length=5, examples=["Jl. Merdeka No. 10, Bandung"])
    program_studi_id: int = Field(..., gt=0, examples=[1])
    jalur_masuk_id: int | None = Field(default=None, gt=0, examples=[2])
    jalur_masuk: JalurMasuk | None = Field(default=None, examples=["SNBT"])

    @field_validator("nama_lengkap", "alamat")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field tidak boleh kosong")
        return stripped

    @field_validator("phone")
    @classmethod
    def validate_indonesia_phone(cls, value: str) -> str:
        cleaned = value.strip()
        if not INDONESIA_PHONE_REGEX.match(cleaned):
            raise ValueError(
                "Format nomor telepon Indonesia tidak valid. "
                "Gunakan awalan 08, 628, atau +628 diikuti 7-11 digit."
            )
        return cleaned

    @field_validator("tanggal_lahir")
    @classmethod
    def validate_birth_date(cls, value: date) -> date:
        if value >= date.today():
            raise ValueError("Tanggal lahir harus sebelum hari ini")
        return value

    @model_validator(mode="after")
    def validate_jalur_masuk_provided(self) -> "CalonMahasiswaCreate":
        if self.jalur_masuk_id is None and self.jalur_masuk is None:
            raise ValueError("Harus menyertakan jalur_masuk_id atau jalur_masuk")
        return self


class CalonMahasiswaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama_lengkap: str
    email: str
    phone: str
    tanggal_lahir: date
    alamat: str
    program_studi_id: int
    jalur_masuk_id: int
    status: StatusPendaftaran
    nim: str | None = None
    created_at: datetime
    approved_at: datetime | None = None
    program_studi: ProgramStudiResponse | None = None
    jalur_masuk: JalurMasukResponse | None = None


class ApprovalResponse(BaseModel):
    message: str
    idempotent: bool = False
    data: CalonMahasiswaResponse


class RejectResponse(BaseModel):
    message: str
    idempotent: bool = False
    data: CalonMahasiswaResponse


class PMBStatsResponse(BaseModel):
    total_pendaftar: int
    by_status: dict[str, int]
    by_jalur_masuk: dict[str, int]
    by_program_studi: dict[str, int]
