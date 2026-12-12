from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.database import Base, SessionLocal, engine
from app.observers.schedule_observer import create_default_schedule_subject
from app.routers.attendance import router as attendance_router
from app.routers.finance import router as finance_router
from app.routers.grades import dosen_form_router as grades_form_router
from app.routers.grades import router as grades_router
from app.routers.krs import router as krs_router
from app.routers.pmb import router as pmb_router
from app.routers.schedules import dashboard_router as schedules_dashboard_router
from app.routers.schedules import router as schedules_router
from app.services.attendance_service import AttendanceError
from app.services.finance_service import FinanceError, seed_default_payment_methods
from app.services.grade_exceptions import GradeError
from app.services.krs_exceptions import KRSError
from app.services.krs_manager import seed_default_krs_data
from app.services.pmb_service import seed_default_jalur_masuk, seed_default_program_studi
from app.services.presensi_port import DictPresensiStub
from app.services.scheduling_exceptions import SchedulingError
from app.services.scheduling_service import seed_default_jadwal_data


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_default_program_studi(db)
        seed_default_jalur_masuk(db)
        seed_default_krs_data(db)
        seed_default_jadwal_data(db)
        seed_default_payment_methods(db)
    finally:
        db.close()

    # Wire Observer Pattern & PresensiPort stub SEKALI saat startup aplikasi
    subject, channels = create_default_schedule_subject(SessionLocal)
    fastapi_app.state.schedule_subject = subject
    fastapi_app.state.notification_channels = channels
    fastapi_app.state.presensi_port = DictPresensiStub()
    yield


app = FastAPI(
    title="SEVIMA-Mini Academic System — Modul PMB",
    description="REST API Penerimaan Mahasiswa Baru (PMB) dengan Generator NIM Thread-Safe & Idempotent.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = [
        {
            "field": ".".join(str(loc) for loc in err.get("loc", [])),
            "message": err.get("msg", "Invalid input"),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": "Validasi input gagal", "errors": errors},
    )


@app.exception_handler(KRSError)
async def krs_exception_handler(_request: Request, exc: KRSError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
    )


@app.exception_handler(SchedulingError)
async def scheduling_exception_handler(
    _request: Request, exc: SchedulingError
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.body(),
    )


@app.exception_handler(GradeError)
async def grade_exception_handler(_request: Request, exc: GradeError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
    )


@app.exception_handler(FinanceError)
async def finance_exception_handler(_request: Request, exc: FinanceError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
    )


@app.exception_handler(AttendanceError)
async def attendance_exception_handler(
    _request: Request, exc: AttendanceError
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
    )


app.include_router(pmb_router)
app.include_router(krs_router)
app.include_router(schedules_router)
app.include_router(schedules_dashboard_router)
app.include_router(grades_router)
app.include_router(grades_form_router)
app.include_router(finance_router)
app.include_router(attendance_router)


@app.get("/", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "module": "PMB"}

