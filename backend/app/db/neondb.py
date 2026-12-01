from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.connection import create_database_engine


def get_engine():
    return create_database_engine()


engine = get_engine()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def test_connection():
    async with engine.connect() as conn:
        from sqlalchemy import text
        await conn.execute(text("SELECT 1"))
