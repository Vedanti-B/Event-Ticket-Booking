from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app


def future(days: float) -> datetime:
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    return now + timedelta(days=days)


def make_event(client, admin_headers, seats=100, **overrides):
    payload = {
        "event_code": "BK-001",
        "name": "Booking Test Event",
        "venue": "Main Hall",
        "category": "Concert",
        "event_datetime": future(10).isoformat(),
        "ticket_price": "200.00",
        "total_seats": seats,
    }
    payload.update(overrides)
    response = client.post("/api/events", json=payload, headers=admin_headers)
    assert response.status_code == 201, response.text
    return response.json()


def book(client, headers, event_id, tickets):
    return client.post(
        f"/api/events/{event_id}/book", json={"tickets": tickets}, headers=headers
    )


def cancel(client, headers, booking_id):
    return client.post(f"/api/bookings/{booking_id}/cancel", headers=headers)


def event_row(db_session, event_id):
    from app.models import Event

    db_session.expire_all()
    return db_session.get(Event, event_id)


def booking_row(db_session, booking_id):
    from app.models import Booking

    db_session.expire_all()
    return db_session.get(Booking, booking_id)


# ---------- Booking ----------

def test_book_tickets_successfully(client, admin_headers, user_headers, db_session):
    event = make_event(client, admin_headers)

    response = book(client, user_headers, event["id"], 1)

    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["event_id"] == event["id"]
    assert body["tickets"] == 1
    assert body["status"] == "confirmed"
    assert body["booking_date"]
    assert body["event"]["name"] == "Booking Test Event"

    stored = booking_row(db_session, body["id"])
    assert stored.tickets == 1
    assert stored.status == "confirmed"
    assert event_row(db_session, event["id"]).available_seats == 99


def test_book_multiple_tickets_reduces_available_seats(
    client, admin_headers, user_headers, db_session
):
    event = make_event(client, admin_headers, seats=100)

    response = book(client, user_headers, event["id"], 4)

    assert response.status_code == 201
    assert response.json()["tickets"] == 4
    row = event_row(db_session, event["id"])
    assert row.available_seats == 96
    assert row.total_seats == 100


def test_book_with_zero_tickets_is_rejected(client, admin_headers, user_headers, db_session):
    event = make_event(client, admin_headers)

    response = book(client, user_headers, event["id"], 0)

    assert response.status_code == 422
    assert event_row(db_session, event["id"]).available_seats == 100


def test_book_with_negative_tickets_is_rejected(client, admin_headers, user_headers, db_session):
    event = make_event(client, admin_headers)

    response = book(client, user_headers, event["id"], -3)

    assert response.status_code == 422
    assert event_row(db_session, event["id"]).available_seats == 100


def test_book_requires_authentication(client, admin_headers):
    event = make_event(client, admin_headers)

    response = client.post(f"/api/events/{event['id']}/book", json={"tickets": 1})

    assert response.status_code == 401


def test_book_nonexistent_event_returns_404(client, user_headers):
    response = book(client, user_headers, 9999, 1)

    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_book_past_event_is_rejected(client, user_headers, db_session):
    from app.models import Event

    past_event = Event(
        event_code="OLD-001",
        name="Finished Event",
        venue="Old Hall",
        category="Other",
        event_datetime=future(-2),
        ticket_price=Decimal("10.00"),
        total_seats=10,
        available_seats=10,
    )
    db_session.add(past_event)
    db_session.commit()

    response = book(client, user_headers, past_event.id, 1)

    assert response.status_code == 400
    assert event_row(db_session, past_event.id).available_seats == 10


def test_book_more_than_available_seats_returns_409(
    client, admin_headers, user_headers, db_session
):
    from app.models import Booking

    event = make_event(client, admin_headers, seats=5)

    response = book(client, user_headers, event["id"], 6)

    assert response.status_code == 409
    assert event_row(db_session, event["id"]).available_seats == 5
    assert db_session.query(Booking).count() == 0


def test_can_book_exactly_all_remaining_seats(client, admin_headers, user_headers, db_session):
    event = make_event(client, admin_headers, seats=5)

    first = book(client, user_headers, event["id"], 5)
    second = book(client, user_headers, event["id"], 1)

    assert first.status_code == 201
    assert event_row(db_session, event["id"]).available_seats == 0
    assert second.status_code == 409


def test_overbooking_is_prevented_across_users(
    client, admin_headers, user_headers, other_user_headers, db_session
):
    event = make_event(client, admin_headers, seats=5)

    first = book(client, user_headers, event["id"], 3)
    second = book(client, other_user_headers, event["id"], 3)

    assert first.status_code == 201
    assert second.status_code == 409
    assert event_row(db_session, event["id"]).available_seats == 2


def test_concurrent_bookings_never_oversell(client, admin_headers, user_headers, db_session):
    from app.models import Booking

    event = make_event(client, admin_headers, seats=5)

    def attempt(_):
        # A separate TestClient per thread. No "with" block, so app startup is not run.
        return book(TestClient(app), user_headers, event["id"], 1).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(attempt, range(10)))

    assert codes.count(201) == 5
    assert codes.count(409) == 5
    assert event_row(db_session, event["id"]).available_seats == 0
    db_session.expire_all()
    confirmed = db_session.query(Booking).filter_by(event_id=event["id"], status="confirmed").all()
    assert sum(b.tickets for b in confirmed) == 5


# ---------- Add seats ----------

def test_admin_adds_seats(client, admin_headers, user_headers, db_session):
    event = make_event(client, admin_headers, seats=100)
    book(client, user_headers, event["id"], 10)

    response = client.post(
        f"/api/events/{event['id']}/add-seats", json={"seats": 50}, headers=admin_headers
    )

    assert response.status_code == 200
    assert response.json()["total_seats"] == 150
    assert response.json()["available_seats"] == 140
    row = event_row(db_session, event["id"])
    assert row.total_seats == 150
    assert row.available_seats == 140


def test_normal_user_cannot_add_seats(client, admin_headers, user_headers, db_session):
    event = make_event(client, admin_headers, seats=100)

    response = client.post(
        f"/api/events/{event['id']}/add-seats", json={"seats": 50}, headers=user_headers
    )

    assert response.status_code == 403
    assert event_row(db_session, event["id"]).total_seats == 100


def test_add_seats_requires_authentication(client, admin_headers):
    event = make_event(client, admin_headers)

    response = client.post(f"/api/events/{event['id']}/add-seats", json={"seats": 5})

    assert response.status_code == 401


def test_add_zero_or_negative_seats_is_rejected(client, admin_headers, db_session):
    event = make_event(client, admin_headers, seats=100)

    for seats in (0, -10):
        response = client.post(
            f"/api/events/{event['id']}/add-seats",
            json={"seats": seats},
            headers=admin_headers,
        )
        assert response.status_code == 422

    assert event_row(db_session, event["id"]).total_seats == 100


def test_add_seats_to_nonexistent_event_returns_404(client, admin_headers):
    response = client.post(
        "/api/events/9999/add-seats", json={"seats": 5}, headers=admin_headers
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


# ---------- My bookings ----------

def test_my_bookings_requires_authentication(client):
    response = client.get("/api/bookings/me")

    assert response.status_code == 401


def test_my_bookings_is_empty_for_new_user(client, user_headers):
    response = client.get("/api/bookings/me", headers=user_headers)

    assert response.status_code == 200
    assert response.json() == []


def test_my_bookings_includes_event_details(client, admin_headers, user_headers):
    event = make_event(client, admin_headers)
    booking = book(client, user_headers, event["id"], 2).json()

    response = client.get("/api/bookings/me", headers=user_headers)

    assert response.status_code == 200
    item = response.json()[0]
    assert item["id"] == booking["id"]
    assert item["tickets"] == 2
    assert item["status"] == "confirmed"
    assert item["booking_date"]
    assert item["event"]["name"] == "Booking Test Event"
    assert item["event"]["venue"] == "Main Hall"
    assert item["event"]["event_datetime"]


def test_my_bookings_shows_only_own_bookings(
    client, admin_headers, user_headers, other_user_headers
):
    event = make_event(client, admin_headers)
    mine = book(client, user_headers, event["id"], 2).json()
    theirs = book(client, other_user_headers, event["id"], 3).json()

    my_list = client.get("/api/bookings/me", headers=user_headers).json()
    their_list = client.get("/api/bookings/me", headers=other_user_headers).json()

    assert [b["id"] for b in my_list] == [mine["id"]]
    assert [b["id"] for b in their_list] == [theirs["id"]]


def test_my_bookings_are_newest_first(client, admin_headers, user_headers):
    event = make_event(client, admin_headers)
    first = book(client, user_headers, event["id"], 1).json()
    second = book(client, user_headers, event["id"], 1).json()

    ids = [b["id"] for b in client.get("/api/bookings/me", headers=user_headers).json()]

    assert ids == [second["id"], first["id"]]


# ---------- Cancellation ----------

def test_cancel_booking_restores_seats(client, admin_headers, user_headers, db_session):
    event = make_event(client, admin_headers, seats=100)
    booking = book(client, user_headers, event["id"], 4).json()
    assert event_row(db_session, event["id"]).available_seats == 96

    response = cancel(client, user_headers, booking["id"])

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert booking_row(db_session, booking["id"]).status == "cancelled"
    assert event_row(db_session, event["id"]).available_seats == 100


def test_repeated_cancellation_does_not_restore_seats_twice(
    client, admin_headers, user_headers, db_session
):
    event = make_event(client, admin_headers, seats=100)
    booking = book(client, user_headers, event["id"], 4).json()

    first = cancel(client, user_headers, booking["id"])
    second = cancel(client, user_headers, booking["id"])

    assert first.status_code == 200
    assert second.status_code == 409
    assert event_row(db_session, event["id"]).available_seats == 100


def test_another_user_cannot_cancel_booking(
    client, admin_headers, user_headers, other_user_headers, db_session
):
    event = make_event(client, admin_headers, seats=100)
    booking = book(client, user_headers, event["id"], 4).json()

    response = cancel(client, other_user_headers, booking["id"])

    assert response.status_code == 403
    assert booking_row(db_session, booking["id"]).status == "confirmed"
    assert event_row(db_session, event["id"]).available_seats == 96


def test_cancel_requires_authentication(client, admin_headers, user_headers):
    event = make_event(client, admin_headers)
    booking = book(client, user_headers, event["id"], 1).json()

    response = client.post(f"/api/bookings/{booking['id']}/cancel")

    assert response.status_code == 401


def test_cancel_nonexistent_booking_returns_404(client, user_headers):
    response = cancel(client, user_headers, 9999)

    assert response.status_code == 404
    assert response.json()["detail"] == "Booking not found"


def test_cancelled_seats_can_be_booked_again(client, admin_headers, user_headers, other_user_headers):
    event = make_event(client, admin_headers, seats=5)
    booking = book(client, user_headers, event["id"], 5).json()
    assert book(client, other_user_headers, event["id"], 1).status_code == 409

    cancel(client, user_headers, booking["id"])

    assert book(client, other_user_headers, event["id"], 5).status_code == 201


# ---------- Deleting events that have bookings ----------

def test_cannot_delete_event_with_active_bookings(
    client, admin_headers, user_headers, db_session
):
    event = make_event(client, admin_headers)
    book(client, user_headers, event["id"], 2)

    response = client.delete(f"/api/events/{event['id']}", headers=admin_headers)

    assert response.status_code == 409
    assert event_row(db_session, event["id"]) is not None


def test_can_delete_event_when_all_bookings_are_cancelled(
    client, admin_headers, user_headers, db_session
):
    from app.models import Booking

    event = make_event(client, admin_headers)
    booking = book(client, user_headers, event["id"], 2).json()
    cancel(client, user_headers, booking["id"])

    response = client.delete(f"/api/events/{event['id']}", headers=admin_headers)

    assert response.status_code == 200
    assert event_row(db_session, event["id"]) is None
    assert db_session.query(Booking).filter_by(event_id=event["id"]).count() == 0