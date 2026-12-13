Event Ticket Booking System

A full-stack event ticket booking application built as a Test-Driven Development (TDD) kata. Users register, browse upcoming events, book and cancel tickets. Administrators create, update and delete events and add seats. The whole application, API and frontend, runs from a single FastAPI server.

. Project Overview

The system lets people discover and book tickets for events such as concerts, conferences, sports matches and plays.

Users can register, log in, search and filter upcoming events, book tickets, view their bookings and cancel them.
Administrators can create, update and delete events and add seats to existing events.
Correctness first: seat counts are updated with atomic database statements so two people can never book the same last seat, and cancelling a booking restores seats exactly once.

The backend is a REST API (FastAPI + SQLAlchemy + SQLite). The frontend is plain HTML, CSS and JavaScript served by the same FastAPI process, so there is no separate frontend build step and no CORS configuration.

2. Features

Authentication and authorization

Registration and login with JWT access tokens (with an expiry time).
Passwords hashed with Argon2; plain-text passwords are never stored.
Two roles: user and admin. Public registration always creates a normal user, even if a client sends "role": "admin".
Admins are created only through a separate command-line script.

Events

Admin create, update and delete.
Authenticated users see upcoming events ordered by date.
Search by name, venue and category; filter by date range and price range; all filters can be combined.
Categories: Concert, Conference, Sports, Theatre, Other.
Deleting an event with active bookings is refused (HTTP 409).

Booking

Book one or more tickets for a future event.
Overbooking is prevented with an atomic conditional UPDATE.
View your own bookings with event details; other users' bookings are never exposed.
Cancel your own booking; seats are restored exactly once and repeated cancellation is rejected.
Admins can add seats to an event.

Frontend

Login and registration, event browsing with search and filters, ticket-style event cards, quantity stepper with live total price, "My bookings" with cancel, and an admin dashboard.
Loading skeletons, empty states, error messages, and handling of missing or expired tokens.

3. Technology Stack
Area	                            Technology
Language                       	Python 3.11+
Web framework	                  FastAPI, served with Uvicorn
Database	                      SQLite (persistent local file)
Authentication	                JWT with PyJWT; password hashing with pwdlib (Argon2)
Frontend	                      HTML5, CSS3, vanilla JavaScript, Fetch API
Testing                        	pytest
Version control               	Git , Github
Development environment	        Visual Studio Code, Windows PowerShell

4. Database Design
- **users**: id, name, email (unique), hashed_password, role, created_at
- **events**: id, event_code (unique), name, venue, category, event_datetime, ticket_price (Numeric), total_seats, available_seats, created_at
- **bookings**: id, user_id (FK), event_id (FK), tickets, booking_date, status (`confirmed` / `cancelled`)


5.Create an Admin
python create_admin.py
Enter name, email, and a password at the hidden prompt.

6.Run the Application
uvicorn app.main:app --reload

7.Run the Tests
cd backend
pytest -q

## AI Tools and Development Assistance

- **AI tool:** Claude (Anthropic) & chatgpt.
- **Purpose:** Architecture planning, code assistance, test-case generation,
  debugging, refactoring, and documentation.
- **How it was used:** Claude generated code and suggested test cases. All
  generated code and tests were reviewed, executed, and verified during
  development; not every suggestion was accepted as-is.
- **TDD:** Development followed Test-Driven Development. Tests were written
  before the corresponding functionality, run to confirm they failed (red),
  and then the minimum implementation was added to make them pass (green),
  followed by refactoring.

  
This project is licensed under the MIT License. 