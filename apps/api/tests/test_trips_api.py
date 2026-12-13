import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from app.core.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
async def setup_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def test_idempotent_trip_creation_and_lifecycle() -> None:
    transport = ASGITransport(app=app)
    idem_key = str(uuid.uuid4())
    payload = {
        "rider_id": "rider_yusuf",
        "pickup": {"lat": 51.4613, "lng": -0.1156},   # Brixton
        "dropoff": {"lat": 51.5072, "lng": -0.1276},  # Central London
    }

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create trip
        res1 = await client.post("/v1/trips", json=payload, headers={"Idempotency-Key": idem_key})
        assert res1.status_code == 201
        trip_id = res1.json()["id"]
        assert res1.json()["status"] == "MATCHING"

        # 2. Duplicate retry with same Idempotency-Key returns exact same trip
        res2 = await client.post("/v1/trips", json=payload, headers={"Idempotency-Key": idem_key})
        assert res2.status_code == 201
        assert res2.json()["id"] == trip_id

        # 3. Illegal jump (MATCHING -> COMPLETED) must fail with 409
        bad_res = await client.patch(
            f"/v1/trips/{trip_id}/status",
            json={"target_status": "COMPLETED", "actor_id": "driver_1"},
        )
        assert bad_res.status_code == 409

        # 4. Valid transition (MATCHING -> DRIVER_ASSIGNED) succeeds
        ok_res = await client.patch(
            f"/v1/trips/{trip_id}/status",
            json={
                "target_status": "DRIVER_ASSIGNED",
                "actor_id": "dispatch_engine",
                "driver_id": "driver_42",
            },
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["driver_id"] == "driver_42"