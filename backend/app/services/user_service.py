"""User management and authentication use-cases."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.security import hash_password, verify_password
from app.models import User
from app.schemas.auth import UserCreate, UserUpdate


class AuthenticationError(AppError):
    status_code = 401
    code = "invalid_credentials"


def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    # Same message whether the email or the password is wrong (no user enumeration)
    if not user or not verify_password(password, user.password_hash):
        raise AuthenticationError("Incorrect email or password")
    if not user.is_active:
        raise AuthenticationError("This account is disabled")
    user.last_login_at = datetime.now(timezone.utc)
    session.commit()
    return user


def create_user(session: Session, data: UserCreate) -> User:
    if session.scalar(select(User).where(func.lower(User.email) == data.email.lower())):
        raise ConflictError(f"A user with email {data.email} already exists")
    user = User(email=data.email.lower(), full_name=data.full_name, role=data.role,
                password_hash=hash_password(data.password), is_active=True)
    session.add(user)
    session.commit()
    return user


def update_user(session: Session, user_id: int, data: UserUpdate, acting_user: User) -> User:
    user = session.get(User, user_id)
    if not user:
        raise NotFoundError(f"User {user_id} not found")
    if user.id == acting_user.id and (data.is_active is False or (data.role and data.role != "admin")):
        raise ConflictError("You cannot deactivate yourself or remove your own admin role")
    if data.full_name is not None:
        user.full_name = data.full_name
    if data.role is not None:
        user.role = data.role
    if data.is_active is not None:
        user.is_active = data.is_active
    if data.password:
        user.password_hash = hash_password(data.password)
    session.commit()
    return user


def list_users(session: Session) -> list[User]:
    return session.scalars(select(User).order_by(User.id)).all()


def ensure_user(session: Session, email: str, password: str, full_name: str, role: str) -> tuple[User, bool]:
    """Idempotently create a user (used by the seed script). Returns (user, created)."""
    user = session.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if user:
        return user, False
    user = User(email=email.lower(), full_name=full_name, role=role, password_hash=hash_password(password))
    session.add(user)
    session.commit()
    return user, True
