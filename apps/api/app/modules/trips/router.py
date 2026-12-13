# apps/api/app/modules/trips/router.py
import uuid
from fastapi import APIRouter, Depends, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.idempotency import IdempotencyGuard, require_idempotency_key
from app.core.redis import get_redis
from app.modules.trips.schemas import CreateTripRequest, TransitionTripRequest, TripResponse
from app.modules.trips.service import TripService

router = APIRouter(prefix="/v1/trips", tags=["trips"])


@router.post("", response_model=TripResponse, status_code=status.HTTP_201_CREATED)
async def create_trip(
    payload: CreateTripRequest,
    idempotency_key: str = Depends(require_idempotency_key),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TripResponse:
    guard = IdempotencyGuard(redis)
    cached = await guard.acquire_or_get_cached("create_trip", idempotency_key)
    if cached is not None:
        return TripResponse.model_validate(cached)

    service = TripService(db, redis)
    trip = await service.create_trip(payload)
    response = TripResponse.model_validate(trip)
    await guard.save_response("create_trip", idempotency_key, response.model_dump(mode="json"))
    return response


@router.patch("/{trip_id}/status", response_model=TripResponse)
async def transition_trip_status(
    trip_id: uuid.UUID,
    payload: TransitionTripRequest,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TripResponse:
    service = TripService(db, redis)
    trip = await service.transition_trip(trip_id, payload)
    return TripResponse.model_validate(trip)