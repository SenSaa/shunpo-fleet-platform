# apps/api/app/modules/trips/service.py
import math
import uuid
from fastapi import HTTPException, status
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.trips.models import Trip, TripEvent, TripStatus
from app.modules.trips.schemas import CreateTripRequest, TransitionTripRequest
from app.modules.trips.state_machine import validate_transition


def _estimate_baseline_fare_gbp(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Fallback Haversine fare estimator until Module D (OSM Routing) is wired in Phase 3."""
    r_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    )
    distance_km = 2 * r_km * math.asin(math.sqrt(a))
    return round(3.50 + (distance_km * 1.85), 2)


class TripService:
    def __init__(self, db: AsyncSession, redis: Redis) -> None:
        self.db = db
        self.redis = redis

    async def create_trip(self, req: CreateTripRequest) -> Trip:
        fare = _estimate_baseline_fare_gbp(
            req.pickup.lat, req.pickup.lng, req.dropoff.lat, req.dropoff.lng
        )
        trip = Trip(
            rider_id=req.rider_id,
            status=TripStatus.MATCHING,
            pickup_lat=req.pickup.lat,
            pickup_lng=req.pickup.lng,
            dropoff_lat=req.dropoff.lat,
            dropoff_lng=req.dropoff.lng,
            estimated_fare_gbp=fare,
        )
        self.db.add(trip)
        await self.db.flush()

        self.db.add(
            TripEvent(
                trip_id=trip.id,
                from_status=None,
                to_status=TripStatus.MATCHING,
                actor_id=req.rider_id,
            )
        )
        await self.db.commit()
        await self.db.refresh(trip)

        # Emit domain event to Redis Stream for Module B (Dispatch) in Phase 2
        await self.redis.xadd(
            "stream:trips",
            {
                "event": "TRIP_MATCHING_REQUESTED",
                "trip_id": str(trip.id),
                "pickup_lat": str(trip.pickup_lat),
                "pickup_lng": str(trip.pickup_lng),
            },
        )
        return trip

    async def transition_trip(self, trip_id: uuid.UUID, req: TransitionTripRequest) -> Trip:
        # Row-level lock (FOR UPDATE) prevents concurrent state corruption
        stmt = select(Trip).where(Trip.id == trip_id).with_for_update()
        result = await self.db.execute(stmt)
        trip = result.scalar_one_or_none()

        if trip is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")

        previous_status = TripStatus(trip.status)
        validate_transition(previous_status, req.target_status)

        if req.target_status == TripStatus.DRIVER_ASSIGNED:
            if not req.driver_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="driver_id is required when assigning a driver.",
                )
            trip.driver_id = req.driver_id

        trip.status = req.target_status
        self.db.add(
            TripEvent(
                trip_id=trip.id,
                from_status=previous_status,
                to_status=req.target_status,
                actor_id=req.actor_id,
            )
        )
        await self.db.commit()
        await self.db.refresh(trip)

        # Broadcast real-time state transition via Pub/Sub
        await self.redis.publish(
            f"channel:trip:{trip.id}",
            f'{{"event":"STATE_CHANGED","status":"{trip.status}","driver_id":"{trip.driver_id or ""}"}}',
        )
        return trip