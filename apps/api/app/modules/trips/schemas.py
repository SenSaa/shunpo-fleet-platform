# apps/api/app/modules/trips/schemas.py
from datetime import datetime
import uuid
from pydantic import BaseModel, Field
from app.modules.trips.models import TripStatus


class Coordinate(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)


class CreateTripRequest(BaseModel):
    rider_id: str = Field(..., min_length=1, max_length=64)
    pickup: Coordinate
    dropoff: Coordinate


class TransitionTripRequest(BaseModel):
    target_status: TripStatus
    actor_id: str = Field(..., min_length=1, max_length=64)
    driver_id: str | None = None


class TripResponse(BaseModel):
    id: uuid.UUID
    rider_id: str
    driver_id: str | None
    status: TripStatus
    pickup_lat: float
    pickup_lng: float
    dropoff_lat: float
    dropoff_lng: float
    estimated_fare_gbp: float
    created_at: datetime

    model_config = {"from_attributes": True}