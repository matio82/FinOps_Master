"""Authentication endpoints: register, login, current user, and company user management."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.core.enums import UserRole
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models.company import Company
from app.models.user import User
from app.schemas.auth import (
    CompanyUserCreate,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter()


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(data: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Register a new user and optionally onboard a new Company as admin."""
    existing = (await db.execute(select(User).where(User.email == data.email.lower()))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="این ایمیل قبلاً ثبت شده است.")

    company_id = data.company_id
    assigned_role = UserRole.EMPLOYEE.value

    if data.company_name and not company_id:
        # Self-serve company onboarding -> creator becomes company admin
        company = Company(name=data.company_name)
        db.add(company)
        await db.flush()
        company_id = company.id
        assigned_role = UserRole.ADMIN.value
    elif company_id:
        comp = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
        if not comp:
            raise HTTPException(status_code=404, detail="شرکت مورد نظر یافت نشد.")
        # Prevent privilege escalation on existing companies: only first user can self-register as admin
        existing_admin = (
            await db.execute(
                select(User.id).where(User.company_id == company_id, User.role == UserRole.ADMIN.value)
            )
        ).first()
        if not existing_admin and data.role == UserRole.ADMIN.value:
            assigned_role = UserRole.ADMIN.value
    elif data.role == UserRole.ADMIN.value:
        # Allow bootstrap super-admin only if system has zero users
        any_user = (await db.execute(select(User.id))).first()
        if not any_user:
            assigned_role = UserRole.ADMIN.value

    user = User(
        company_id=company_id,
        name=data.name,
        email=data.email.lower(),
        phone=data.phone,
        hashed_password=hash_password(data.password),
        role=assigned_role,
        is_active=True,
    )
    db.add(user)
    await db.flush()

    token = create_access_token(user.id, user.company_id, user.role)
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Authenticate user with email & password and issue JWT."""
    user = (await db.execute(select(User).where(User.email == data.email.lower()))).scalar_one_or_none()
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ایمیل یا رمز عبور اشتباه است.",
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="حساب کاربری غیرفعال است.")

    token = create_access_token(user.id, user.company_id, user.role)
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Return currently authenticated user profile."""
    return current_user


@router.post("/users", response_model=UserResponse, status_code=201)
async def create_company_user(
    data: CompanyUserCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only endpoint to create accountant/employee/viewer users within the same company."""
    if not current_user.company_id:
        raise HTTPException(status_code=400, detail="ابتدا یک شرکت برای ادمین تعریف کنید.")

    existing = (await db.execute(select(User).where(User.email == data.email.lower()))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="این ایمیل قبلاً ثبت شده است.")

    role_val = UserRole(data.role).value
    user = User(
        company_id=current_user.company_id,
        name=data.name,
        email=data.email.lower(),
        phone=data.phone,
        hashed_password=hash_password(data.password),
        role=role_val,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return user
