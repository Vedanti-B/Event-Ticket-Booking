from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)
from app.database import get_db
from app.models import Event, User, utcnow
from app.schemas import (
    EventCreate,
    EventOut,
    EventUpdate,
    LoginRequest,
    TokenResponse,
    UserCreate,
    UserOut,
)

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
events_router = APIRouter(prefix="/api/events", tags=["events"])


# ---------- Auth ----------

@auth_router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    email = payload.email.lower()

    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")

    # Role is always "user": public registration can never create an admin.
    user = User(
        name=payload.name,
        email=email,
        hashed_password=hash_password(payload.password),
        role="user",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Two simultaneous registrations with the same email
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")
    db.refresh(user)
    return user


@auth_router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))

    # Same message for unknown email and wrong password (no account enumeration)
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user_id=user.id, email=user.email, role=user.role)
    return TokenResponse(access_token=token, user=user)


@auth_router.get("/me", response_model=UserOut)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user


# ---------- Events ----------

def _get_event_or_404(db: Session, event_id: int) -> Event:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    return event


@events_router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    if db.scalar(select(Event).where(Event.event_code == payload.event_code)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Event code already exists")

    event = Event(
        event_code=payload.event_code,
        name=payload.name,
        venue=payload.venue,
        category=payload.category,
        event_datetime=payload.event_datetime,
        ticket_price=payload.ticket_price,
        total_seats=payload.total_seats,
        available_seats=payload.total_seats,
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Event code already exists")
    db.refresh(event)
    return event


@events_router.get("", response_model=list[EventOut])
def list_events(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    stmt = (
        select(Event)
        .where(Event.event_datetime > utcnow())
        .order_by(Event.event_datetime, Event.id)
    )
    return db.scalars(stmt).all()


@events_router.get("/search", response_model=list[EventOut])
def search_events(
    name: str | None = None,
    venue: str | None = None,
    category: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    stmt = select(Event).where(Event.event_datetime > utcnow())

    if name:
        stmt = stmt.where(Event.name.icontains(name, autoescape=True))
    if venue:
        stmt = stmt.where(Event.venue.icontains(venue, autoescape=True))
    if category:
        stmt = stmt.where(func.lower(Event.category) == category.strip().lower())
    if date_from:
        stmt = stmt.where(Event.event_datetime >= datetime.combine(date_from, time.min))
    if date_to:  # inclusive: up to the end of that day
        stmt = stmt.where(
            Event.event_datetime < datetime.combine(date_to + timedelta(days=1), time.min)
        )
    if min_price is not None:
        stmt = stmt.where(Event.ticket_price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Event.ticket_price <= max_price)

    return db.scalars(stmt.order_by(Event.event_datetime, Event.id)).all()


@events_router.put("/{event_id}", response_model=EventOut)
def update_event(
    event_id: int,
    payload: EventUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    event = _get_event_or_404(db, event_id)
    changes = payload.model_dump(exclude_unset=True)

    if "total_seats" in changes:
        sold = event.total_seats - event.available_seats
        new_total = changes["total_seats"]
        if new_total < sold:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Cannot reduce total seats below the {sold} seats already booked",
            )
        event.available_seats = new_total - sold

    for field, value in changes.items():
        setattr(event, field, value)

    db.commit()
    db.refresh(event)
    return event


@events_router.delete("/{event_id}")
def delete_event(
    event_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    event = _get_event_or_404(db, event_id)
    db.delete(event)
    db.commit()
    return {"detail": "Event deleted"}