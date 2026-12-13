# apps/api/app/main.py
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.database import Base, engine
from app.modules.trips.router import router as trips_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="Uber-Like Hybrid Fleet Platform", version="0.1.0", lifespan=lifespan)
app.include_router(trips_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}