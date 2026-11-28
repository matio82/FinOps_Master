"""Pydantic schemas for authentication and user registration."""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str = Field(..., min_length=6)
    phone: Optional[str] = None
    company_name: Optional[str] = None
    company_id: Optional[uuid.UUID] = None
    role: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: Optional[uuid.UUID] = None
    name: str
    email: str
    phone: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class CompanyUserCreate(BaseModel):
    name: str
    email: str
    password: str = Field(..., min_length=6)
    phone: Optional[str] = None
    role: str = "employee"
