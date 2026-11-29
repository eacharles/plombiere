import asyncio

import pytest

import plombiere  # noqa: F401 — triggers node-type registration and SQLAlchemy table setup
from tisserande.db.base import Base, close_db, init_db
from tisserande.tracking.decorator import reset as reset_tracking

DB_URL = "sqlite+aiosqlite://"


def pytest_collection_modifyitems(items):
    """Run non-dashboard tests before dashboard (Selenium) tests.

    Dashboard tests leave aiosqlite engine state that makes asyncio.run()
    deadlock in subsequent synchronous fixtures.  Running them last avoids
    the issue without requiring any inter-module cleanup.
    """
    dashboard = [i for i in items if "dashboard" in str(i.fspath)]
    others = [i for i in items if "dashboard" not in str(i.fspath)]
    items[:] = others + dashboard


@pytest.fixture(autouse=True)
def _setup_db():
    """Initialize DB for each test with in-memory SQLite."""
    asyncio.run(close_db())
    init_db(DB_URL)

    async def _create_tables():
        from macon.db.session import get_session

        async with get_session() as session:
            conn = await session.connection()
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create_tables())
    yield
    reset_tracking()
    asyncio.run(close_db())
