from fastapi import APIRouter
from app.api.v1 import analytics, auth, hardware, organizations, parking, payments, reservations, ws

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(parking.router)
api_router.include_router(reservations.router)
api_router.include_router(payments.router)
api_router.include_router(hardware.router)
api_router.include_router(analytics.router)
api_router.include_router(ws.router)
