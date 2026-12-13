from datetime import timedelta

from app.auth import verify_password
from app.models import User

VALID_USER = {
    "name": "Vedanti",
    "email": "vedanti@example.com",
    "password": "Password123",
}


def register(client, payload=None):
    return client.post("/api/auth/register", json=payload or VALID_USER)


def login(client, email=VALID_USER["email"], password=VALID_USER["password"]):
    return client.post("/api/auth/login", json={"email": email, "password": password})


# ---------- Registration ----------

def test_register_user_successfully(client):
    response = register(client)

    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["name"] == "Vedanti"
    assert body["email"] == "vedanti@example.com"
    assert body["role"] == "user"
    assert "password" not in body
    assert "hashed_password" not in body


def test_register_duplicate_email_is_rejected(client):
    register(client)
    response = register(client)

    assert response.status_code == 409
    assert "already" in response.json()["detail"].lower()


def test_register_duplicate_email_is_case_insensitive(client):
    register(client)
    response = register(client, {**VALID_USER, "email": "VEDANTI@example.com"})

    assert response.status_code == 409


def test_register_invalid_email_is_rejected(client):
    response = register(client, {**VALID_USER, "email": "not-an-email"})

    assert response.status_code == 422


def test_register_short_password_is_rejected(client):
    response = register(client, {**VALID_USER, "password": "short"})

    assert response.status_code == 422


def test_register_ignores_admin_role_in_payload(client, db_session):
    response = register(client, {**VALID_USER, "role": "admin"})

    assert response.status_code == 201
    assert response.json()["role"] == "user"
    user = db_session.query(User).filter_by(email=VALID_USER["email"]).one()
    assert user.role == "user"


def test_password_is_hashed_with_argon2(client, db_session):
    register(client)

    user = db_session.query(User).filter_by(email=VALID_USER["email"]).one()
    assert user.hashed_password != VALID_USER["password"]
    assert user.hashed_password.startswith("$argon2")
    assert verify_password(VALID_USER["password"], user.hashed_password)


# ---------- Login ----------

def test_login_successfully(client):
    registered = register(client).json()
    response = login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"] == {
        "id": registered["id"],
        "email": VALID_USER["email"],
        "role": "user",
    }


def test_login_with_incorrect_password(client):
    register(client)
    response = login(client, password="WrongPassword1")

    assert response.status_code == 401


def test_login_with_unknown_email(client):
    response = login(client, email="nobody@example.com")

    assert response.status_code == 401


# ---------- Token protection (GET /api/auth/me is the protected route) ----------

def test_protected_route_without_token_returns_401(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_protected_route_with_invalid_token_returns_401(client):
    response = client.get(
        "/api/auth/me", headers={"Authorization": "Bearer not.a.valid.token"}
    )

    assert response.status_code == 401


def test_protected_route_with_valid_token_returns_current_user(client):
    register(client)
    token = login(client).json()["access_token"]

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json()["email"] == VALID_USER["email"]
    assert response.json()["role"] == "user"


def test_protected_route_with_expired_token_returns_401(client):
    from app.auth import create_access_token

    register(client)
    expired = create_access_token(
        user_id=1,
        email=VALID_USER["email"],
        role="user",
        expires_delta=timedelta(minutes=-5),
    )

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401