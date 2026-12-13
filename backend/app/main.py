from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (registers the tables on Base.metadata)
from app.database import Base, engine
from app.routes import auth_router, bookings_router, events_router

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Event Ticket Booking System", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(events_router)
app.include_router(bookings_router)

# Mounted LAST: API routes and /docs are matched first, then everything else is
# served from the frontend folder. Same origin, so no CORS configuration needed.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")