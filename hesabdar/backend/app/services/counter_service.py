"""Atomic sequence counter helper compatible with PostgreSQL and SQLite."""

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import NumberCounter


async def next_sequence_value(db: AsyncSession, scope: str, initial_floor: int = 0) -> int:
    """Atomically increment and return the next integer value for a named scope."""
    stmt = (
        update(NumberCounter)
        .where(NumberCounter.scope == scope)
        .values(current_value=NumberCounter.current_value + 1)
        .returning(NumberCounter.current_value)
    )
    res = await db.execute(stmt)
    val = res.scalar_one_or_none()
    if val is not None:
        return int(val)

    # First time creating this scope counter
    try:
        async with db.begin_nested():
            counter = NumberCounter(scope=scope, current_value=initial_floor + 1)
            db.add(counter)
            await db.flush()
            return int(counter.current_value)
    except IntegrityError:
        res = await db.execute(stmt)
        val = res.scalar_one()
        return int(val)
