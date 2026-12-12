from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.services.attendance_service import DEFAULT_RATE_LIMITER
from app.services.finance_service import seed_default_payment_methods
from app.services.krs_manager import seed_default_krs_data
from app.services.pmb_service import seed_default_jalur_masuk, seed_default_program_studi
from app.services.scheduling_service import seed_default_jadwal_data


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, future=True
    )

    db = TestingSessionLocal()
    seed_default_program_studi(db)
    seed_default_jalur_masuk(db)
    seed_default_krs_data(db)
    seed_default_jadwal_data(db, include_intentional_conflicts=True)
    seed_default_payment_methods(db)
    DEFAULT_RATE_LIMITER.reset()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()
