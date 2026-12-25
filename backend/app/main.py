import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.db import engine, init_db
from app.errors import install_error_handlers
from app.routes import auth, cart, catalog, orders

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
install_error_handlers(app)
for module in (auth, catalog, cart, orders):
    app.include_router(module.router)


@app.get("/health")
@app.get("/healthz", include_in_schema=False)
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/ready")
def ready() -> dict:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ready"}
