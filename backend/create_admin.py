"""Create an administrator account.

Usage (from the backend folder, with the virtual environment active):

    python create_admin.py
    python create_admin.py --name "Site Admin" --email admin@example.com

The password is always entered through a hidden prompt, never as an argument,
so it does not end up in your shell history.
"""
import argparse
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers the tables on Base.metadata)
from app.auth import hash_password
from app.database import Base, SessionLocal, engine
from app.models import ROLE_ADMIN, User
from app.schemas import UserCreate


def create_admin(db: Session, name: str, email: str, password: str) -> User:
    # Same validation rules as public registration (email format, password length).
    data = UserCreate(name=name, email=email, password=password)
    normalized_email = data.email.lower()

    if db.scalar(select(User).where(User.email == normalized_email)) is not None:
        raise ValueError(f"A user with email {normalized_email} already exists")

    admin = User(
        name=data.name,
        email=normalized_email,
        hashed_password=hash_password(data.password),
        role=ROLE_ADMIN,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an administrator account.")
    parser.add_argument("--name", help="Admin display name")
    parser.add_argument("--email", help="Admin email address")
    args = parser.parse_args()

    name = args.name or input("Admin name: ").strip()
    email = args.email or input("Admin email: ").strip()
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Confirm password: "):
        print("Error: passwords do not match.", file=sys.stderr)
        return 1

    Base.metadata.create_all(bind=engine)  # works even before the server first ran
    with SessionLocal() as db:
        try:
            admin = create_admin(db, name, email, password)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    print(f"Admin created: {admin.email} (id {admin.id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())