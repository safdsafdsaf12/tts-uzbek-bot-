from fastapi import FastAPI

from api.routes_tts import router as tts_router
from tts_core.db import engine
from tts_core.models import Base


app = FastAPI()
app.include_router(tts_router)


@app.on_event("startup")
async def startup() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
