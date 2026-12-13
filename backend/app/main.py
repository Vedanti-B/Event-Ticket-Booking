from fastapi import FastAPI

from app.routes import auth_router

app = FastAPI(title="Event Ticket Booking System")
app.include_router(auth_router)