from datetime import datetime, timedelta, timezone
from decimal import Decimal


def future(days: float) -> datetime:
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    return now + timedelta(days=days)


def event_payload(**overrides):
    data = {
        "event_code": "MUS-001",
        "name": "Summer Music Fest",
        "venue": "City Arena",
        "category": "Concert",
        "event_datetime": future(10).isoformat(),
        "ticket_price": "500.00",
        "total_seats": 100,
    }
    data.update(overrides)
    return data


def create_event(client, headers, **overrides):
    return client.post("/api/events", json=event_payload(**overrides), headers=headers)


def get_event_from_db(db_session, event_id):
    from app.models import Event

    db_session.expire_all()
    return db_session.get(Event, event_id)


# ---------- Create ----------

def test_admin_creates_event(client, admin_headers, db_session):
    response = create_event(client, admin_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["event_code"] == "MUS-001"
    assert body["name"] == "Summer Music Fest"
    assert body["venue"] == "City Arena"
    assert body["category"] == "Concert"
    assert Decimal(str(body["ticket_price"])) == Decimal("500.00")
    assert body["total_seats"] == 100
    assert body["available_seats"] == 100
    assert body["created_at"]

    stored = get_event_from_db(db_session, body["id"])
    assert stored.event_code == "MUS-001"
    assert stored.available_seats == 100


def test_normal_user_cannot_create_event(client, user_headers):
    response = create_event(client, user_headers)

    assert response.status_code == 403


def test_unauthenticated_user_cannot_create_event(client):
    response = client.post("/api/events", json=event_payload())

    assert response.status_code == 401


def test_duplicate_event_code_is_rejected(client, admin_headers):
    create_event(client, admin_headers)
    response = create_event(client, admin_headers, name="Another Event")

    assert response.status_code == 409


def test_negative_ticket_price_is_rejected(client, admin_headers):
    response = create_event(client, admin_headers, ticket_price="-1.00")

    assert response.status_code == 422


def test_negative_total_seats_is_rejected(client, admin_headers):
    response = create_event(client, admin_headers, total_seats=-5)

    assert response.status_code == 422


def test_zero_total_seats_is_rejected(client, admin_headers):
    response = create_event(client, admin_headers, total_seats=0)

    assert response.status_code == 422


def test_invalid_category_is_rejected(client, admin_headers):
    response = create_event(client, admin_headers, category="Circus")

    assert response.status_code == 422


def test_event_in_the_past_is_rejected(client, admin_headers):
    response = create_event(
        client, admin_headers, event_datetime=future(-2).isoformat()
    )

    assert response.status_code == 422


def test_category_is_case_insensitive_and_stored_canonically(client, admin_headers):
    response = create_event(client, admin_headers, category="concert")

    assert response.status_code == 201
    assert response.json()["category"] == "Concert"


# ---------- List ----------

def test_list_events_requires_authentication(client):
    response = client.get("/api/events")

    assert response.status_code == 401


def test_list_events_returns_only_upcoming_sorted_by_date(
    client, admin_headers, user_headers, db_session
):
    from app.models import Event

    create_event(client, admin_headers, event_code="LATE", event_datetime=future(30).isoformat())
    create_event(client, admin_headers, event_code="SOON", event_datetime=future(5).isoformat())
    db_session.add(
        Event(
            event_code="PAST",
            name="Old Event",
            venue="Old Hall",
            category="Other",
            event_datetime=future(-3),
            ticket_price=Decimal("10.00"),
            total_seats=10,
            available_seats=10,
        )
    )
    db_session.commit()

    response = client.get("/api/events", headers=user_headers)

    assert response.status_code == 200
    assert [e["event_code"] for e in response.json()] == ["SOON", "LATE"]


# ---------- Search and filter ----------

def seed_events(client, admin_headers):
    create_event(
        client, admin_headers, event_code="MUS-001", name="Summer Music Fest",
        venue="City Arena", category="Concert", ticket_price="500.00",
        event_datetime=future(10).isoformat(),
    )
    create_event(
        client, admin_headers, event_code="TECH-001", name="Tech Conf 2027",
        venue="Expo Centre", category="Conference", ticket_price="1500.00",
        event_datetime=future(20).isoformat(),
    )
    create_event(
        client, admin_headers, event_code="CRI-001", name="Cricket Final",
        venue="City Stadium", category="Sports", ticket_price="250.00",
        event_datetime=future(30).isoformat(),
    )


def search(client, headers, **params):
    response = client.get("/api/events/search", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [e["event_code"] for e in response.json()]


def test_search_requires_authentication(client):
    response = client.get("/api/events/search")

    assert response.status_code == 401


def test_search_by_name_is_partial_and_case_insensitive(client, admin_headers, user_headers):
    seed_events(client, admin_headers)

    assert search(client, user_headers, name="music") == ["MUS-001"]


def test_search_by_venue(client, admin_headers, user_headers):
    seed_events(client, admin_headers)

    assert search(client, user_headers, venue="city") == ["MUS-001", "CRI-001"]


def test_search_by_category_is_case_insensitive(client, admin_headers, user_headers):
    seed_events(client, admin_headers)

    assert search(client, user_headers, category="concert") == ["MUS-001"]
    assert search(client, user_headers, category="Sports") == ["CRI-001"]


def test_search_by_date_range(client, admin_headers, user_headers):
    seed_events(client, admin_headers)

    codes = search(
        client,
        user_headers,
        date_from=future(15).date().isoformat(),
        date_to=future(25).date().isoformat(),
    )

    assert codes == ["TECH-001"]


def test_search_by_price_range(client, admin_headers, user_headers):
    seed_events(client, admin_headers)

    assert search(client, user_headers, min_price=300, max_price=1000) == ["MUS-001"]
    assert search(client, user_headers, min_price=1000) == ["TECH-001"]
    assert search(client, user_headers, max_price=300) == ["CRI-001"]


def test_search_with_combined_filters(client, admin_headers, user_headers):
    seed_events(client, admin_headers)

    codes = search(
        client, user_headers, name="Music", category="concert", min_price=100, max_price=1000
    )

    assert codes == ["MUS-001"]


def test_search_with_no_matches_returns_empty_list(client, admin_headers, user_headers):
    seed_events(client, admin_headers)

    assert search(client, user_headers, name="does-not-exist") == []


# ---------- Update ----------

def test_admin_updates_event(client, admin_headers, db_session):
    event_id = create_event(client, admin_headers).json()["id"]

    response = client.put(
        f"/api/events/{event_id}",
        json={"name": "Winter Music Fest", "ticket_price": "750.00"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Winter Music Fest"
    stored = get_event_from_db(db_session, event_id)
    assert stored.name == "Winter Music Fest"
    assert stored.ticket_price == Decimal("750.00")
    assert stored.venue == "City Arena"  # untouched fields stay the same


def test_normal_user_cannot_update_event(client, admin_headers, user_headers):
    event_id = create_event(client, admin_headers).json()["id"]

    response = client.put(
        f"/api/events/{event_id}", json={"name": "Hacked"}, headers=user_headers
    )

    assert response.status_code == 403


def test_update_nonexistent_event_returns_404(client, admin_headers):
    response = client.put("/api/events/9999", json={"name": "X"}, headers=admin_headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_update_with_negative_price_is_rejected(client, admin_headers):
    event_id = create_event(client, admin_headers).json()["id"]

    response = client.put(
        f"/api/events/{event_id}", json={"ticket_price": "-5.00"}, headers=admin_headers
    )

    assert response.status_code == 422


def test_update_total_seats_adjusts_available_seats(client, admin_headers, db_session):
    event_id = create_event(client, admin_headers, total_seats=100).json()["id"]
    stored = get_event_from_db(db_session, event_id)
    stored.available_seats = 60  # simulate 40 tickets already sold
    db_session.commit()

    response = client.put(
        f"/api/events/{event_id}", json={"total_seats": 50}, headers=admin_headers
    )

    assert response.status_code == 200
    assert response.json()["total_seats"] == 50
    assert response.json()["available_seats"] == 10


def test_update_total_seats_below_sold_seats_is_rejected(client, admin_headers, db_session):
    event_id = create_event(client, admin_headers, total_seats=100).json()["id"]
    stored = get_event_from_db(db_session, event_id)
    stored.available_seats = 60  # 40 sold
    db_session.commit()

    response = client.put(
        f"/api/events/{event_id}", json={"total_seats": 30}, headers=admin_headers
    )

    assert response.status_code == 400
    stored = get_event_from_db(db_session, event_id)
    assert stored.total_seats == 100
    assert stored.available_seats == 60


# ---------- Delete ----------

def test_admin_deletes_event(client, admin_headers, db_session):
    event_id = create_event(client, admin_headers).json()["id"]

    response = client.delete(f"/api/events/{event_id}", headers=admin_headers)

    assert response.status_code == 200
    assert get_event_from_db(db_session, event_id) is None


def test_normal_user_cannot_delete_event(client, admin_headers, user_headers, db_session):
    event_id = create_event(client, admin_headers).json()["id"]

    response = client.delete(f"/api/events/{event_id}", headers=user_headers)

    assert response.status_code == 403
    assert get_event_from_db(db_session, event_id) is not None


def test_delete_nonexistent_event_returns_404(client, admin_headers):
    response = client.delete("/api/events/9999", headers=admin_headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"