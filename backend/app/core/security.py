import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

settings = get_settings()
_ph = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_secure_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sign_qr_token(raw_token: str, organization_id: uuid.UUID, reservation_id: uuid.UUID) -> str:
    msg = f"{raw_token}:{organization_id}:{reservation_id}".encode("utf-8")
    sig = hmac.new(settings.QR_HMAC_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:16]
    return f"PFQR.{raw_token}.{sig}"


def extract_raw_qr_token(qr_payload: str) -> str:
    if qr_payload.startswith("PFQR."):
        parts = qr_payload.split(".")
        if len(parts) == 3:
            return parts[1]
    return qr_payload


def verify_qr_signature(qr_payload: str, organization_id: uuid.UUID, reservation_id: uuid.UUID) -> bool:
    if not qr_payload.startswith("PFQR."):
        return True
    parts = qr_payload.split(".")
    if len(parts) != 3:
        return False
    raw_token, provided_sig = parts[1], parts[2]
    msg = f"{raw_token}:{organization_id}:{reservation_id}".encode("utf-8")
    expected_sig = hmac.new(settings.QR_HMAC_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:16]
    return hmac.compare_digest(provided_sig, expected_sig)


def create_access_token(
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    role: str | None,
    is_super_admin: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "org_id": str(organization_id) if organization_id else None,
        "role": role,
        "is_super_admin": is_super_admin,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": expire,
        "type": "access",
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
