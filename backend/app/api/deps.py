from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.cabinets import cabinet_session

DbSession = AsyncSession


async def get_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Yield the financial session for the authenticated request."""
    async with cabinet_session(request.state.identity["cabinet"]) as session:
        yield session
