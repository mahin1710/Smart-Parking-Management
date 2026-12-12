import os
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Use an isolated in-memory/temp SQLite DB for tests
TEST_DB_URL = "sqlite+aiosqlite:///./test_parkflow.db"
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["SYNC_DATABASE_URL"] = "sqlite:///./test_parkflow.db"
os.environ["SSLCOMMERZ_MOCK_MODE"] = "true"

from app.core.rate_limit import _local_buckets  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.db.seed import seed_data  # noqa: E402
from app.main import app  # noqa: E402
import app.db.session as session_module  # noqa: E402


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    if os.path.exists("./test_parkflow.db"):
        os.remove("./test_parkflow.db")

    engine = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    async_session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    # Point seed_data's AsyncSessionLocal to test engine
    session_module.AsyncSessionLocal = async_session
    import app.db.seed as seed_module
    seed_module.AsyncSessionLocal = async_session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await seed_data()

    async def override_get_db():
        async with async_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield engine
    await engine.dispose()
    if os.path.exists("./test_parkflow.db"):
        os.remove("./test_parkflow.db")


@pytest_asyncio.fixture
async def client(test_engine):
    _local_buckets.clear()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
