import os
import tempfile
from pathlib import Path

# These must be set BEFORE any app module is imported, so the test suite never
# depends on backend/.env and can never touch the real event_booking.db.
# (load_dotenv() does not override variables that are already set.)
os.environ["JWT_SECRET_KEY"] = "test-secret-key-used-only-by-the-test-suite-0123456789"
os.environ["JWT_ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "60"
os.environ["DATABASE_URL"] = "sqlite:///" + (
    Path(tempfile.gettempdir()) / "event_booking_pytest_guard.db"
).as_posix()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def session_factory(tmp_path):
    """A fresh temporary SQLite database for every test."""
    db_file = (tmp_path / "test.db").as_posix()
    engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


@pytest.fixture()
def db_session(session_factory):
    """Direct DB access for verifying database state inside tests."""
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(session_factory):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # No "with" block: app startup (which creates tables on the real engine)
    # is intentionally not run in tests.
    yield TestClient(app)
    app.dependency_overrides.clear()