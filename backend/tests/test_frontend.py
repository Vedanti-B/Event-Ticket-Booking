def test_root_serves_frontend_html(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Event Ticket Booking" in response.text


def test_stylesheet_is_served(client):
    response = client.get("/style.css")

    assert response.status_code == 200
    assert "text/css" in response.headers["content-type"]


def test_script_is_served(client):
    response = client.get("/script.js")

    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]


def test_api_routes_still_work_next_to_frontend(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")


def test_unknown_api_path_returns_json_404(client):
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_swagger_docs_still_available(client):
    assert client.get("/docs").status_code == 200