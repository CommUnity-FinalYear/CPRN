import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import structlog

from . import models, database

# Configure structlog
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.dict_tracebacks,
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables
    logger.info("initializing_database")
    async with database.engine.begin() as conn:
        await conn.run_sync(models.Base.metadata.create_all)
    logger.info("database_initialized")
    yield
    # Cleanup on shutdown
    logger.info("shutting_down")

app = FastAPI(title="CPRN Backend API", lifespan=lifespan)

@app.get("/")
async def read_root():
    logger.info("read_root_accessed")
    return {"Hello": "World"}

@app.get("/health")
async def health_check(db: AsyncSession = Depends(database.get_db)):
    try:
        # Simple query to check database connection
        await db.execute(text("SELECT 1"))
        logger.info("health_check_success")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        logger.error("health_check_failed", error=str(e))
        return {"status": "unhealthy", "database": "disconnected", "error": str(e)}
