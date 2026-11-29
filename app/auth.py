import os
import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, ApiKey, utcnow

SECRET_KEY = os.environ.get("TINY_RMS_SECRET_KEY", "tiny-rms-default-secret-key-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24 * 7  # 7 days
COOKIE_NAME = "tiny_rms_token"


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    try:
        algo, iterations_str, salt, hash_hex = stored_hash.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iterations_str),
        )
        return secrets.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def create_access_token(user: User) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> Tuple[str, str, str]:
    raw_key = f"rms_{secrets.token_urlsafe(24)}"
    prefix = f"{raw_key[:12]}..."
    return raw_key, prefix, hash_api_key(raw_key)


def extract_token(request: Request) -> Optional[str]:
    api_key_header = request.headers.get("X-API-Key") or request.headers.get("x-api-key")
    if api_key_header and api_key_header.strip():
        return api_key_header.strip()
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip()
    query_api_key = request.query_params.get("api_key")
    if query_api_key and query_api_key.strip():
        return query_api_key.strip()
    cookie_token = request.cookies.get(COOKIE_NAME)
    if cookie_token:
        return cookie_token
    query_token = request.query_params.get("token")
    if query_token:
        return query_token
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Provide an X-API-Key header, Bearer token, or session cookie.",
        )

    # 1. Check if token is a persistent AI / External API Key (starts with 'rms_')
    if token.startswith("rms_"):
        key_hash = hash_api_key(token)
        api_key = (
            db.query(ApiKey)
            .filter(ApiKey.key_hash == key_hash, ApiKey.is_active == True)
            .first()
        )
        if not api_key or not api_key.user or not api_key.user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked API key",
            )
        api_key.last_used_at = utcnow()
        db.commit()
        return api_key.user

    # 2. Standard JWT session token
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        )
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return current_user


def require_write_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role == "GUEST":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guest account has view and check-out permissions only",
        )
    return current_user


def ensure_guest_user(db: Session, is_active: bool = False) -> User:
    guest = db.query(User).filter(User.username == "guest").first()
    if not guest:
        guest = User(
            username="guest",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="GUEST",
            is_active=is_active,
        )
        db.add(guest)
        db.commit()
        db.refresh(guest)
    else:
        changed = False
        if guest.role != "GUEST":
            guest.role = "GUEST"
            changed = True
        if guest.is_active != is_active:
            guest.is_active = is_active
            changed = True
        if changed:
            db.commit()
            db.refresh(guest)
    return guest


def ensure_default_admin(db: Session) -> None:
    count = db.query(User).count()
    if count == 0:
        admin_username = os.environ.get("TINY_RMS_ADMIN_USER", "admin")
        admin_password = os.environ.get("TINY_RMS_ADMIN_PASSWORD", "admin123")
        admin = User(
            username=admin_username,
            password_hash=hash_password(admin_password),
            role="ADMIN",
            is_active=True,
        )
        db.add(admin)
        db.commit()
