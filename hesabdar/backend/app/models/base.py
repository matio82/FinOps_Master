"""Shared SQLAlchemy column types and mixins compatible with PostgreSQL and SQLite."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Uuid
from sqlalchemy.dialects.postgresql import JSONB

# Uses native JSONB on PostgreSQL and standard JSON on SQLite
JSONType = JSON().with_variant(JSONB, "postgresql")

# Cross-dialect UUID type (native UUID on PostgreSQL, 32-hex CHAR on SQLite)
UUIDType = Uuid(as_uuid=True)


def utcnow() -> datetime:
    """Return naive UTC datetime for consistent SQLAlchemy timestamp defaults."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_uuid() -> uuid.UUID:
    """Generate a new UUID4."""
    return uuid.uuid4()


def timestamp_column(nullable: bool = False):
    """Reusable DateTime mapped_column factory."""
    from sqlalchemy.orm import mapped_column

    return mapped_column(DateTime, default=utcnow, nullable=nullable)
