"""Security helpers: bcrypt password hashing, JWT tokens, and Fernet secret encryption."""

import base64
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt

from app.config import settings

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 12  # 12 hours


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    user_id: uuid.UUID,
    company_id: Optional[uuid.UUID],
    role: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a signed JWT access token carrying user ID, tenant company_id, and role."""
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "company_id": str(company_id) if company_id else None,
        "role": role,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise ValueError("Invalid or expired token") from exc


def _fernet() -> Fernet:
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret_dict(data: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Encrypt sensitive config dictionary (bank API keys, bot tokens) at rest."""
    if not data:
        return None
    if "__encrypted__" in data:
        return data
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    token = _fernet().encrypt(raw).decode("ascii")
    return {"__encrypted__": token}


def decrypt_secret_dict(data: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Decrypt a stored encrypted secret dictionary."""
    if not data:
        return {}
    if "__encrypted__" not in data:
        return data
    try:
        raw = _fernet().decrypt(data["__encrypted__"].encode("ascii"))
        return json.loads(raw.decode("utf-8"))
    except (InvalidToken, ValueError):
        return {}


def mask_sensitive_number(value: Optional[str]) -> Optional[str]:
    """Mask card numbers, IBANs, or long bank account numbers for safe UI/API display."""
    if not value:
        return value
    s = value.strip()
    if len(s) <= 8:
        return s
    return f"{s[:4]}{'*' * (len(s) - 8)}{s[-4:]}"
