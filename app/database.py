import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base

# Dependency to get DB session
# Fetch DATABASE_URL from environment or construct it from component parts (mostly for fallback if outside docker)
DATABASE_URL = os.getenv(
    "DATABASE_URL", 
    "postgresql+asyncpg://myuser:mypassword@localhost:5444/cprndb"
)

engine = create_async_engine(DATABASE_URL)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

Base = declarative_base()

async def get_db():
    async with AsyncSessionLocal() as db:
        yield db
