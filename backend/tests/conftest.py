"""Pytest configuration and isolated async SQLite fixtures for backend tests."""

import os
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Force isolated test SQLite URL before importing app
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_hesabdar.db"
os.environ["DEBUG"] = "false"
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["CLAUDE_API_KEY"] = ""

import app.models  # noqa: F401, E402
from app.database import Base, create_engine_for_url, get_db  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest_asyncio.fixture(scope="function")
async def db_session(tmp_path) -> AsyncGenerator[AsyncSession, None]:
    """Provide a fresh isolated SQLite file database for every test function."""
    db_file = tmp_path / "test_case.db"
    engine = create_engine_for_url(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an HTTPX AsyncClient wired to the test database session."""
    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def register_company_admin(
    client: AsyncClient,
    company_name: str,
    email: str,
    password: str = "StrongPass123!",
    name: str = "مدیر مالی",
) -> tuple[str, str]:
    """Register a company + admin user and return (company_id, access_token)."""
    resp = await client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password, "company_name": company_name},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["user"]["company_id"], data["access_token"]
