from datetime import datetime, timezone
from decimal import Decimal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.models import utcnow

CATEGORIES = ["Concert", "Conference", "Sports", "Theatre", "Other"]


# ---------- Users / auth ----------

class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: TokenUser


# ---------- Events ----------

def _normalize_category(value):
    if isinstance(value, str):
        for category in CATEGORIES:
            if category.lower() == value.strip().lower():
                return category
    raise ValueError(f"Category must be one of: {', '.join(CATEGORIES)}")


def _require_future(value: datetime | None) -> datetime | None:
    if value is None:
        return value
    if value.tzinfo is not None:  # store everything as naive UTC
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    if value <= utcnow():
        raise ValueError("Event date must be in the future")
    return value


class EventCreate(BaseModel):
    event_code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    venue: str = Field(min_length=1, max_length=200)
    category: str
    event_datetime: datetime
    ticket_price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    total_seats: int = Field(ge=1)

    @field_validator("event_code", "name", "venue")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Must not be blank")
        return value

    @field_validator("category", mode="before")
    @classmethod
    def validate_category(cls, value):
        return _normalize_category(value)

    @field_validator("event_datetime")
    @classmethod
    def validate_future(cls, value):
        return _require_future(value)


class EventUpdate(BaseModel):
    """Partial update. event_code and available_seats cannot be set directly."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    venue: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = None
    event_datetime: datetime | None = None
    ticket_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    total_seats: int | None = Field(default=None, ge=1)

    @field_validator("category", mode="before")
    @classmethod
    def validate_category(cls, value):
        return _normalize_category(value)

    @field_validator("event_datetime")
    @classmethod
    def validate_future(cls, value):
        return _require_future(value)

    @model_validator(mode="after")
    def reject_explicit_nulls(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_code: str
    name: str
    venue: str
    category: str
    event_datetime: datetime
    ticket_price: Decimal
    total_seats: int
    available_seats: int
    created_at: datetime


# ---------- Bookings ----------

class BookingCreate(BaseModel):
    tickets: int = Field(ge=1)


class AddSeats(BaseModel):
    seats: int = Field(ge=1)


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    tickets: int
    booking_date: datetime
    status: str
    event: EventOut