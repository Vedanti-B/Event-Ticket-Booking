import pytest

from app.auth import verify_password
from app.models import User
from create_admin import create_admin


def test_create_admin_creates_user_with_admin_role(db_session):
    user = create_admin(db_session, "Site Admin", "admin@example.com", "StrongPass123")

    stored = db_session.query(User).filter_by(email="admin@example.com").one()
    assert stored.id == user.id
    assert stored.role == "admin"
    assert stored.name == "Site Admin"


def test_create_admin_hashes_password_with_argon2(db_session):
    create_admin(db_session, "Site Admin", "admin@example.com", "StrongPass123")

    stored = db_session.query(User).filter_by(email="admin@example.com").one()
    assert stored.hashed_password != "StrongPass123"
    assert stored.hashed_password.startswith("$argon2")
    assert verify_password("StrongPass123", stored.hashed_password)


def test_create_admin_lowercases_email(db_session):
    create_admin(db_session, "Site Admin", "Admin@Example.COM", "StrongPass123")

    assert db_session.query(User).filter_by(email="admin@example.com").count() == 1


def test_create_admin_rejects_duplicate_email(db_session):
    create_admin(db_session, "Site Admin", "admin@example.com", "StrongPass123")

    with pytest.raises(ValueError, match="already exists"):
        create_admin(db_session, "Second Admin", "admin@example.com", "AnotherPass123")

    assert db_session.query(User).count() == 1


def test_create_admin_rejects_weak_password(db_session):
    with pytest.raises(ValueError):
        create_admin(db_session, "Site Admin", "admin@example.com", "short")

    assert db_session.query(User).count() == 0


def test_create_admin_rejects_invalid_email(db_session):
    with pytest.raises(ValueError):
        create_admin(db_session, "Site Admin", "not-an-email", "StrongPass123")

    assert db_session.query(User).count() == 0


def test_created_admin_can_log_in_and_has_admin_role(client, db_session):
    create_admin(db_session, "Site Admin", "admin@example.com", "StrongPass123")

    response = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "StrongPass123"},
    )

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"