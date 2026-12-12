from datetime import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class JadwalPayload(BaseModel):
    kelas_id: int = Field(..., gt=0, examples=[1])
    ruangan_kode: str = Field(..., min_length=1, max_length=20, examples=["A101"])
    dosen_id: int = Field(..., gt=0, examples=[1])
    hari: int = Field(..., ge=1, le=6, examples=[1])
    jam_mulai: time = Field(..., examples=["08:00:00"])
    jam_selesai: time = Field(..., examples=["09:40:00"])

    @model_validator(mode="after")
    def validate_time_order(self) -> "JadwalPayload":
        if self.jam_mulai >= self.jam_selesai:
            raise ValueError("jam_mulai harus lebih kecil daripada jam_selesai")
        return self


class JadwalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kelas_id: int
    ruangan_kode: str
    dosen_id: int
    hari: int
    jam_mulai: time
    jam_selesai: time
    sequence: int = 0


class ConflictItemResponse(BaseModel):
    type: Literal["room_conflict", "lecturer_conflict"]
    affected: list[int]


class ConflictsListResponse(BaseModel):
    total_conflicts: int
    conflicts: list[ConflictItemResponse]
