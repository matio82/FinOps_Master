"""FastAPI authentication, RBAC, and multi-tenant isolation dependencies."""

import uuid
from typing import Callable, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import UserRole
from app.core.security import decode_access_token
from app.database import get_db
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve authenticated active user from Bearer JWT token."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="احراز هویت معتبر نیست؛ لطفاً وارد حساب خود شوید.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        sub = payload.get("sub")
        if not sub:
            raise credentials_exc
        user_id = uuid.UUID(sub)
    except Exception:
        raise credentials_exc

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user or not user.is_active:
        raise credentials_exc
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Dependency enforcing role-based access control."""
    allowed = {r.value for r in allowed_roles}

    async def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="دسترسی شما برای انجام این عملیات کافی نیست.",
            )
        return current_user

    return _checker


def resolve_company_scope(
    current_user: User,
    requested_company_id: Optional[uuid.UUID] = None,
) -> Optional[uuid.UUID]:
    """Enforce strict multi-tenant isolation for non-superadmin users."""
    if current_user.company_id is not None:
        if requested_company_id is not None and requested_company_id != current_user.company_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="دسترسی به داده‌های شرکت دیگر مجاز نیست.",
            )
        return current_user.company_id
    return requested_company_id
